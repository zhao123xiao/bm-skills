"""Internal fixed-label server for a single frame; no image inference, OCR, storage, or requests out."""
import json, os, re, uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from common import frame_label


class Label(BaseHTTPRequestHandler):
    server_version='Label/1';sys_version=''
    def log_message(self,*_):pass
    def resp(self,st,d,ct='application/json'):
        raw=d.encode() if isinstance(d,str) else json.dumps(d,ensure_ascii=False).encode();self.send_response(st);self.send_header('Content-Type',ct);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path=='/health':return self.resp(200,{'ok':True,'model':'whitebox-label-stub'})
        if self.path=='/v1/models':return self.resp(200,{'object':'list','data':[{'id':'whitebox-label-stub','object':'model'}]})
        self.resp(404,{})
    def do_POST(self):
        if self.path!='/v1/chat/completions':return self.resp(404,{})
        try:
            n=int(self.headers.get('Content-Length',0));
            if not 0<n<=24*1024*1024:return self.resp(413,{})
            body=json.loads(self.rfile.read(n));texts=[]
            for m in body['messages']:
                val=m.get('content');texts.extend([val] if isinstance(val,str) else [x.get('text','') for x in val if x.get('type')=='text'])
            prompt="\n".join(texts)
            match=re.findall(r'<<WB_LABEL:([^<>\r\n]{1,180})>>',prompt)
            if not match or len(match)!=prompt.count("<<WB_LABEL:") or set(match)!={self.server.label}:return self.resp(422,{'error':'missing_or_wrong_marker'})
            label=match[0];cid='chatcmpl-'+uuid.uuid4().hex;model='whitebox-label-stub'
            if body.get('stream'):
                parts=[]
                for delta,finish in [({'role':'assistant','content':label},None),({},'stop')]:parts.append('data: '+json.dumps({'id':cid,'model':model,'object':'chat.completion.chunk','choices':[{'index':0,'delta':delta,'finish_reason':finish}]},ensure_ascii=False)+'\n\n')
                return self.resp(200,''.join(parts)+'data: [DONE]\n\n','text/event-stream')
            self.resp(200,{'id':cid,'object':'chat.completion','model':model,'choices':[{'index':0,'message':{'role':'assistant','content':label},'finish_reason':'stop'}]})
        except (ValueError,KeyError,TypeError):self.resp(400,{'error':'bad_request'})


if __name__=='__main__':
    c=json.loads(Path('/run/secrets/project.json').read_text());s=ThreadingHTTPServer(('0.0.0.0',3301),Label);s.label=frame_label(c['name'],c['frame'],c['total']);s.serve_forever()
