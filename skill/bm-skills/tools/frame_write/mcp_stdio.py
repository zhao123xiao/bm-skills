"""Local MCP adapter for a preconfigured package/scope. Newline-delimited JSON-RPC on stdio."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
if __package__:
    from .common import Fault, ident
else:  # direct script inside an extracted release
    from common import Fault, ident

PROTOCOLS=('2025-11-25','2025-06-18','2025-03-26','2024-11-05')
TOOLS={'frame_preflight':('Verify manifest and authorized project; no upload.','',True),
       'write_one_frame':('Submit only the configured original frame. Requires user approval.', '--apply',False),
       'resume_frame_receipt':('Resume an existing submission and save the persisted image vector locally; never uploads.', '--resume',True)}


def execute(settings, name):
    cmd=[sys.executable,'-B',str(Path(__file__).with_name('one_frame.py')),'--package',str(settings.package),'--kb',settings.kb,'--name',settings.name,'--frame',str(settings.frame),'--total',str(settings.total),'--out',str(settings.out),'--credential-file',str(settings.credential_file),'--wait','15']
    if TOOLS[name][1]:cmd.append(TOOLS[name][1])
    try:
        p=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,encoding='utf-8',errors='replace',timeout=190)
    except subprocess.TimeoutExpired:
        return {'isError':True,'content':[{'type':'text','text':'Timeout; use resume_frame_receipt, do not resubmit.'}]}
    # Only the client summaries are returned; neither secrets nor the full vector are sent to the agent.
    return {'isError':bool(p.returncode),'content':[{'type':'text','text':(p.stdout+'\n'+p.stderr).strip()[-3000:]}]}


def handle(r, settings):
    i=r.get('id'); meth=r.get('method'); params=r.get('params') or {}
    def error(code,msg):return {'jsonrpc':'2.0','id':i,'error':{'code':code,'message':msg}}
    if r.get('jsonrpc')!='2.0' or not isinstance(params,dict):return error(-32600,'Invalid Request')
    if i is None:return None
    if meth=='initialize':
        ver=params.get('protocolVersion');res={'protocolVersion':ver if ver in PROTOCOLS else PROTOCOLS[0],'capabilities':{'tools':{}},'serverInfo':{'name':'bm-frame-write-local','version':'1.0.0'}}
    elif meth=='ping':res={}
    elif meth=='tools/list':res={'tools':[{'name':k,'description':v[0],'inputSchema':{'type':'object','properties':{},'additionalProperties':False},'annotations':{'readOnlyHint':v[2],'destructiveHint':False,'openWorldHint':True}} for k,v in TOOLS.items()]}
    elif meth=='tools/call':
        name=params.get('name');args=params.get('arguments',{});
        if name not in TOOLS or args!={}:return error(-32602,'Unknown tool or invalid arguments')
        res=execute(settings,name)
    else:return error(-32601,'Method not found')
    return {'jsonrpc':'2.0','id':i,'result':res}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--package',type=Path,required=True);p.add_argument('--kb',required=True);p.add_argument('--name',required=True);p.add_argument('--total',type=int,default=133);p.add_argument('--frame',type=int,default=1);p.add_argument('--out',type=Path,required=True);p.add_argument('--credential-file',type=Path,required=True);args=p.parse_args();ident(args.kb)
    for line in sys.stdin.buffer:
        try:
            if len(line)>32768: raise ValueError('request too large')
            req=json.loads(line);reply=handle(req,args) if isinstance(req,dict) else {'jsonrpc':'2.0','id':None,'error':{'code':-32600,'message':'Invalid Request'}}
        except (ValueError,KeyError,TypeError,Fault,OSError):reply={'jsonrpc':'2.0','id':None,'error':{'code':-32603,'message':'Invalid request or local adapter unavailable'}}
        if reply is not None:print(json.dumps(reply,ensure_ascii=True,separators=(',',':')),flush=True)


if __name__ == '__main__':
    main()
