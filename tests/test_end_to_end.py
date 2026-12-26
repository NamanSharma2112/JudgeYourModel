"""Runs the real CLI and LiteLLM against a small OpenAI-compatible server."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import litellm
import pytest
from typer.testing import CliRunner

from judgeyourmodel.cli import app
from judgeyourmodel.config import Model
from judgeyourmodel.runner import call_model


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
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


def invoke(*args):
    return CliRunner().invoke(app, list(args))


def test_run_report_and_cache(bench, server, tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-real-secret")
    config = bench()
    result = invoke("run", config)
    assert result.exit_code == 0, result.output
    assert "good is the most accurate, with 8 of 8 right" in result.output
    html = (tmp_path / "report.html").read_text()
    assert "$2.00" in html  # (1000 * $1 + 100 * $10) / 1M, times 1,000 examples
    assert "&lt;b&gt;nope&lt;/b&gt;" in html and "<b>nope</b>" not in html
    assert "https://" not in html  # nothing loads from the network
    assert len(server.calls) == 16
    assert not any("sk-real-secret" in auth for _, auth in server.calls)

    assert invoke("run", config).exit_code == 0
    assert invoke("report", config).exit_code == 0
    assert len(server.calls) == 16  # all from the cache

    invoke("run", config, "--refresh", "--limit", "2")
    assert len(server.calls) == 20


def test_changing_the_prompt_asks_again(bench, server):
    invoke("run", bench())
    result = invoke("report", bench(prompt="Shout: {{text}}"))
    assert result.exit_code == 1 and "no saved answer for 8 of 8" in result.output
    assert len(server.calls) == 16


def test_failed_calls_count_as_wrong_and_are_not_cached(bench, server, tmp_path):
    config = bench(models=("good", "broken"))
    result = invoke("run", config)
    assert result.exit_code == 0 and "bad request from test" in result.output
    assert "8 calls failed" in (tmp_path / "report.html").read_text()
    invoke("run", config)
    assert [m for m, _ in server.calls].count("broken") == 16
    assert [m for m, _ in server.calls].count("good") == 8


def test_custom_scorer(bench, tmp_path):
    (tmp_path / "s.py").write_text(
        "def half(output, expected, inputs):\n    return 1.0 if output == expected else 0.5\n")
    result = invoke("run", bench(score={"type": "custom", "function": "s.py:half"}))
    assert result.exit_code == 0, result.output
    assert "scored 0.50" in (tmp_path / "report.html").read_text()


def test_missing_key_stops_before_any_call(bench, server):
    config = bench()
    raw = json.loads(open(config).read())
    raw["models"][1]["api_key_env"] = "JYM_TEST_UNSET"
    open(config, "w").write(json.dumps(raw))
    result = invoke("run", config)
    assert result.exit_code == 1 and "JYM_TEST_UNSET is not set" in result.output
    assert server.calls == []


def test_hosted_models_use_list_prices_or_say_unknown():
    messages = [{"role": "user", "content": "hello"}]
    params = {"mock_response": "hi there"}
    known = call_model(Model("openai/gpt-4o-mini", "a", params=params), messages, 5)
    unknown = call_model(Model("openai/no-such-model", "b", params=params), messages, 5)
    assert known.output == "hi there" and 0 < known.cost < 0.001
    assert unknown.output == "hi there" and unknown.cost is None


@pytest.mark.parametrize("error, calls", [
    (litellm.RateLimitError("slow down", "openai", "m"), 3),
    (litellm.Timeout("too slow", "m", "openai"), 1),
    (litellm.AuthenticationError("bad key", "openai", "m"), 1),
])
def test_only_temporary_errors_are_retried(monkeypatch, error, calls):
    seen = []

    def fail(**kwargs):
        seen.append(kwargs)
        raise error

    monkeypatch.setattr(litellm, "completion", fail)
    monkeypatch.setattr("time.sleep", lambda s: None)
    answer = call_model(Model("openai/m", "m"), [], 1)
    assert len(seen) == calls and type(error).__name__ in answer.error
