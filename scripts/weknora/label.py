"""Docker-internal fixed marker echo. No inference, storage or outbound requests."""

from http.server import ThreadingHTTPServer
from wb_label_stub import H


class Label(H):
    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self._json(404, {})
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or len(length) > 8 or not 0 < int(length) <= 24 * 1024**2:
            return self._json(413, {})
        self.connection.settimeout(20)
        return super().do_POST()


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 3301), Label).serve_forever()
