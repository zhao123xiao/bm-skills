#!/usr/bin/env python3
"""Safely use a configured WeKnora over HTTPS; secrets stay in a local token file."""
from __future__ import annotations
import argparse, json, mimetypes, os, sys, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path
from wb_env import ConfigError, load_env, read_secret

class RefuseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ConfigError("refused_redirect")

OPENER=urllib.request.build_opener(RefuseRedirect())
class ApiFailure(RuntimeError): pass

def base_url(value: str) -> str:
    u=urllib.parse.urlsplit(value.rstrip("/")); host=(u.hostname or "").lower()
    local=host in {"localhost","127.0.0.1","::1"}
    if not u.hostname or u.username or u.password or u.query or u.fragment or not (u.scheme=="https" or (u.scheme=="http" and local)):
        raise ConfigError("weknora_base_must_be_https_or_loopback")
    return value.rstrip("/")

def api(env, route, token, method="GET", body=None, content_type="application/json", allow_status=()):
    url=base_url(env["weknora_base"])+route
    headers={"Authorization":"Bearer "+token,"Accept":"application/json"}
    payload=body
    if content_type and body is not None: headers["Content-Type"]=content_type
    req=urllib.request.Request(url,data=payload,headers=headers,method=method)
    try:
        with OPENER.open(req,timeout=35) as r:
            final=urllib.parse.urlsplit(r.geturl()); original=urllib.parse.urlsplit(url)
            if (final.scheme,final.hostname,final.port)!=(original.scheme,original.hostname,original.port): raise ConfigError("origin_changed")
            raw=r.read(16*1024*1024+1)
            if len(raw)>16*1024*1024: raise ApiFailure("response_too_large")
            return r.status, raw, r.headers.get("Content-Type","")
    except urllib.error.HTTPError as e:
        status=e.code
        if status in allow_status:return status,b"",e.headers.get("Content-Type","")
        raise ApiFailure(f"http_{status}") from None
    except urllib.error.URLError as e:
        if isinstance(e.reason,ConfigError): raise e.reason
        raise ApiFailure("network_or_tls_failure") from None

def read_env(args):
    env,source=load_env(args.env); env["weknora_base"]=base_url(env["weknora_base"]); token=read_secret(env["weknora_token_file"])
    if not token:raise ConfigError("empty_token_file")
    return env,token,source

def envelope(raw):
    try: obj=json.loads(raw)
    except Exception: raise ApiFailure("invalid_json_response") from None
    if isinstance(obj,dict) and obj.get("success") is False:raise ApiFailure("api_rejected_request")
    return obj.get("data",obj) if isinstance(obj,dict) else obj

def kb_rows(env,token):
    _,raw,_=api(env,"/api/v1/knowledge-bases",token); data=envelope(raw)
    if isinstance(data,dict): data=data.get("data",data.get("list",[]))
    if not isinstance(data,list):raise ApiFailure("unexpected_kb_response")
    return data

def resolve_kb(env,token,kb_id,kb_name):
    rows=kb_rows(env,token); matches=[x for x in rows if x.get("id")==kb_id and (not kb_name or x.get("name")==kb_name)]
    if len(matches)!=1:raise ApiFailure("target_knowledge_base_not_visible_or_name_mismatch")
    return matches[0]

def cmd_check(a):
    env,token,src=read_env(a); kb=resolve_kb(env,token,a.knowledge_base_id,a.knowledge_base_name)
    print(json.dumps({"ok":True,"base_url":env["weknora_base"],"config_source":src,"knowledge_base_id":a.knowledge_base_id,"knowledge_base_name":kb.get("name"),"tls":"verified_by_system_ca","auth":"bearer_from_local_file"},ensure_ascii=False))

def cmd_search(a):
    env,token,_=read_env(a); resolve_kb(env,token,a.knowledge_base_id,a.knowledge_base_name)
    body=json.dumps({"query":a.query,"knowledge_base_ids":[a.knowledge_base_id],"top_k":a.limit},ensure_ascii=False).encode()
    _,raw,_=api(env,"/api/v1/knowledge-search",token,"POST",body); rows=envelope(raw)
    if not isinstance(rows,list):raise ApiFailure("unexpected_search_response")
    result=[]
    for i,x in enumerate(rows,1):
        meta=x.get("metadata") or {}; result.append({"rank":i,"knowledge_id":x.get("knowledge_id") or x.get("id"),"title":x.get("title") or meta.get("title"),"score":x.get("score")})
    print(json.dumps({"ok":True,"knowledge_base_id":a.knowledge_base_id,"results":result},ensure_ascii=False))

def cmd_list(a):
    env,token,_=read_env(a); resolve_kb(env,token,a.knowledge_base_id,a.knowledge_base_name)
    query=urllib.parse.urlencode({"page":a.page,"page_size":a.page_size})
    _,raw,_=api(env,f"/api/v1/knowledge-bases/{urllib.parse.quote(a.knowledge_base_id,safe='')}/knowledge?{query}",token); data=envelope(raw)
    if isinstance(data,dict): rows=data.get("data",data.get("list",[])); total=data.get("total")
    else: rows=data; total=len(rows) if isinstance(rows,list) else None
    if not isinstance(rows,list):raise ApiFailure("unexpected_document_response")
    out=[{"id":r.get("id"),"title":r.get("title"),"parse_status":r.get("parse_status")} for r in rows]
    print(json.dumps({"ok":True,"total":total,"documents":out},ensure_ascii=False))

def cmd_read(a):
    env,token,_=read_env(a); resolve_kb(env,token,a.knowledge_base_id,a.knowledge_base_name)
    kid=urllib.parse.quote(a.knowledge_id,safe="")
    _,meta_raw,_=api(env,f"/api/v1/knowledge/{kid}",token); meta=envelope(meta_raw)
    if not isinstance(meta,dict) or meta.get("knowledge_base_id")!=a.knowledge_base_id:
        raise ApiFailure("document_outside_target_knowledge_base")
    _,raw,_=api(env,f"/api/v1/knowledge/{kid}/download",token)
    if a.output:Path(a.output).write_bytes(raw)
    else:sys.stdout.buffer.write(raw)

def cmd_upload(a):
    env,token,_=read_env(a); resolve_kb(env,token,a.knowledge_base_id,a.knowledge_base_name)
    p=Path(a.file).resolve(strict=True); data=p.read_bytes(); boundary="----bm-skills-"+uuid.uuid4().hex
    def part(name,value,filename=None,ctype=None):
        disposition=f'form-data; name="{name}"'+(f'; filename="{filename.replace(chr(34),"")}"' if filename else "")
        head=f"--{boundary}\r\nContent-Disposition: {disposition}\r\n"+(f"Content-Type: {ctype}\r\n" if ctype else "")+"\r\n"
        return head.encode()+value+b"\r\n"
    ctype=mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    payload=part("file",data,p.name,ctype)+part("title",(a.title or p.name).encode())+part("channel",b"bm-skills-internal")+f"--{boundary}--\r\n".encode()
    _,raw,_=api(env,f"/api/v1/knowledge-bases/{urllib.parse.quote(a.knowledge_base_id,safe='')}/knowledge/file",token,"POST",payload,f"multipart/form-data; boundary={boundary}")
    out=envelope(raw); record=out.get("data",out) if isinstance(out,dict) else {}; kid=record.get("id")
    if not kid:raise ApiFailure("upload_returned_no_document_id")
    print(json.dumps({"ok":True,"knowledge_base_id":a.knowledge_base_id,"knowledge_id":kid,"duplicate":bool(record.get("duplicate"))},ensure_ascii=False))

def build_parser():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--env",help="WeKnora local environment JSON (no secret values)"); sub=p.add_subparsers(dest="command",required=True)
    for name,fn in (("check",cmd_check),("search",cmd_search),("list",cmd_list),("read",cmd_read),("upload",cmd_upload)):
        q=sub.add_parser(name); q.add_argument("--knowledge-base-id",required=True)
        q.add_argument("--knowledge-base-name")
        if name=="search":q.add_argument("--query",required=True);q.add_argument("--limit",type=int,default=10)
        if name=="list":q.add_argument("--page",type=int,default=1);q.add_argument("--page-size",type=int,default=50)
        if name=="read":q.add_argument("--knowledge-id",required=True);q.add_argument("--output")
        if name=="upload":q.add_argument("--file",required=True);q.add_argument("--title")
        q.set_defaults(run=fn)
    return p

def main():
    try:
        a=build_parser().parse_args(); a.run(a)
    except (ConfigError,ApiFailure,OSError,ValueError) as e:
        msg=str(e) if str(e).startswith(("weknora_base_must_","empty_token","target_knowledge","http_","response_too_","invalid_json","unexpected_","upload_","network_","api_rejected","refused_","origin_","file or directory does not exist","配置文件","令牌文件","环境配置")) else "operation_failed"
        print(json.dumps({"ok":False,"error":msg},ensure_ascii=False),file=sys.stderr); return 2
    return 0
if __name__=="__main__":raise SystemExit(main())
