import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            time.sleep(self.server.delay)
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.server.calls.append((body["model"], self.headers["Authorization"]))
            text = body["messages"][0]["content"]
            if body["model"] == "broken":
                status, reply = 400, {"error": {"message": "bad request from test"}}
            else:
                answer = text.upper() if body["model"] == "good" else "<b>nope</b>"
                status, reply = 200, {
                    "id": "1", "object": "chat.completion", "created": 1, "model": body["model"],
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": answer}}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100}}
            data = json.dumps(reply).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.calls = []
    httpd.delay = 0
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()


@pytest.fixture
def bench(tmp_path, server):
    (tmp_path / "d.csv").write_text("text,expected\n" + "".join(f"w{i},W{i}\n" for i in range(8)))

    def write(models=("good", "bad"), **changes):
        base = f"http://127.0.0.1:{server.server_port}/v1"
        config = {"name": "Shout", "data": "d.csv", "prompt": "{{text}}", "models": [
            {"model": f"openai/{m}", "name": m, "api_base": base,
             "price": {"input": 1, "output": 10}} for m in models], **changes}
        (tmp_path / "b.yaml").write_text(json.dumps(config))
        return str(tmp_path / "b.yaml")

    return write
