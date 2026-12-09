"""whitebox-label-stub：给 WeKnora 用的"假视觉模型"（OpenAI chat 兼容）。

不调用任何模型。WeKnora 写图片描述时会把知识库/单文件 vlm_config.custom_instructions
拼进提示词；本服务从提示词里取出 <<WB_LABEL:...>> 标记中的文字原样返回，
用于白模全帧入库时把描述固定为「<视频>白膜参考NNN」，只为让 WeKnora 生成图像向量。

只监听 127.0.0.1；不校验 Authorization（只在本机、只回显标记）。
用法：python -I wb_label_stub.py [--port 3301]
接口：GET /health, GET /v1/models, POST /v1/chat/completions（支持 stream）
"""
import argparse, json, re, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "whitebox-label-stub"
MARK = re.compile(r"<<WB_LABEL:([^<>]{1,200})>>")
STATS = {"requests": 0, "labeled": 0, "unlabeled": 0}


def extract_label(body):
    texts = []
    for m in body.get("messages") or []:
        c = m.get("content") if isinstance(m, dict) else None
        if isinstance(c, str):
            texts.append(c)
        elif isinstance(c, list):
            texts += [p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text"]
    hit = MARK.search("\n".join(texts))
    return hit.group(1).strip() if hit else None


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _json(self, status, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.rstrip("/") in ("/health", ""):
            return self._json(200, {"ok": True, "model": MODEL, **STATS})
        if self.path.rstrip("/") in ("/v1/models", "/models"):
            return self._json(200, {"object": "list", "data": [{"id": MODEL, "object": "model", "owned_by": "local"}]})
        return self._json(404, {"error": {"message": "not found"}})

    def do_POST(self):
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self._json(404, {"error": {"message": "not found"}})
        n = int(self.headers.get("Content-Length", "0") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._json(400, {"error": {"message": "bad json"}})
        STATS["requests"] += 1
        label = extract_label(body)
        if label:
            STATS["labeled"] += 1
        else:
            STATS["unlabeled"] += 1
            label = "白膜参考帧"  # 无标记时的兜底，保证 image_vector 仍可生成
        cid, now, model = "chatcmpl-" + uuid.uuid4().hex, int(time.time()), body.get("model") or MODEL
        usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            for delta, fin in (({"role": "assistant", "content": label}, None), ({}, "stop")):
                chunk = {"id": cid, "object": "chat.completion.chunk", "created": now, "model": model,
                         "choices": [{"index": 0, "delta": delta, "finish_reason": fin}]}
                self.wfile.write(("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            return
        return self._json(200, {"id": cid, "object": "chat.completion", "created": now, "model": model,
                                "choices": [{"index": 0, "message": {"role": "assistant", "content": label},
                                             "finish_reason": "stop"}], "usage": usage})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=3301)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    print(f"whitebox-label-stub listening on 127.0.0.1:{a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
