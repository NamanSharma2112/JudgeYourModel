"""Drives `jym ui` over HTTP, against the small model server from conftest."""

import http.client
import json
import threading
import time
from pathlib import Path

import pytest

from judgeyourmodel.config import load_config
from judgeyourmodel.server import find_benchmarks, make_server


@pytest.fixture
def ui(tmp_path):
    httpd = make_server(tmp_path, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def ask(method, path, headers=None, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", httpd.server_port)
        connection.request(method, path, body=body, headers=headers or {})
        reply = connection.getresponse()
        return reply.status, reply.read().decode()

    yield ask
    httpd.shutdown()


def finish(ui):
    for _ in range(200):
        progress = json.loads(ui("GET", "/progress?b=b.yaml")[1])
        if not progress["running"]:
            return progress
        time.sleep(0.05)
    raise AssertionError("the run never finished")


def test_run_from_the_browser(bench, server, ui):
    bench()
    assert "/benchmark?b=b.yaml" in ui("GET", "/")[1]
    status, html = ui("GET", "/benchmark?b=b.yaml")
    assert status == 200 and "is ready to run" in html
    assert ui("POST", "/run?b=b.yaml", {"X-JYM": "1"})[0] == 200
    progress = finish(ui)
    assert progress["error"] == ""
    assert [c["v"] for c in progress["models"][0]["cells"]] == [1.0] * 8
    assert "good is the most accurate" in ui("GET", "/benchmark?b=b.yaml")[1]
    assert len(server.calls) == 16


def test_failed_calls_still_show_after_a_run(bench, ui):
    bench(models=("good", "broken"))
    ui("POST", "/run?b=b.yaml", {"X-JYM": "1"})
    finish(ui)
    assert "8 calls failed" in ui("GET", "/benchmark?b=b.yaml")[1]


def test_stop_keeps_answers(bench, server, ui):
    server.delay = 0.1
    bench()
    ui("POST", "/run?b=b.yaml", {"X-JYM": "1"})
    status, body = ui("POST", "/run?b=b.yaml", {"X-JYM": "1"})
    assert status == 400 and "already running" in body
    ui("POST", "/stop?b=b.yaml", {"X-JYM": "1"})
    assert "Stopped" in finish(ui)["error"]
    assert 0 < len(server.calls) < 16


def test_other_websites_are_refused(bench, server, ui):
    bench()
    assert ui("POST", "/run?b=b.yaml")[0] == 403
    assert ui("GET", "/", {"Host": "evil.example"})[0] == 403
    assert ui("GET", "/benchmark?b=../../etc/passwd")[0] == 404
    assert server.calls == []


def test_find_benchmarks_skips_other_yaml(bench, tmp_path):
    bench()
    (tmp_path / "ci.yaml").write_text("on: push")
    (tmp_path / "bad.yaml").write_text("a: [")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "b.yaml").write_text((tmp_path / "b.yaml").read_text())
    assert list(find_benchmarks(tmp_path)) == ["b.yaml"]


@pytest.mark.parametrize("name", ["ui.css", "panel.js"])
def test_homepage_uses_the_current_panel(name):
    root = Path(__file__).parent.parent
    assert (root / "docs" / name).read_text() == (root / "judgeyourmodel/static" / name).read_text(), \
        "run scripts/build_docs.py"


FORM = {"name": "My Test!", "csv": "text,total,day\n\"a, b\",5,2026-01-02\nc,6,\n", "score": "field",
        "prompt": "Read this:\n{{text}}", "answers": {"total": "number", "day": "date"},
        "models": [{"model": "openai/gpt-4o-mini", "name": "", "api_base": "", "input": "", "output": ""}]}


def submit(ui, **changes):
    status, body = ui("POST", "/create", {"X-JYM": "1"}, json.dumps({**FORM, **changes}))
    return status, json.loads(body)


def test_create_saves_a_benchmark_that_loads(ui, tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert submit(ui) == (200, {"b": "my-test/benchmark.yaml"})
    assert submit(ui) == (200, {"b": "my-test-2/benchmark.yaml"})  # never overwrites
    cfg = load_config(tmp_path / "my-test/benchmark.yaml")
    assert (cfg.name, cfg.prompt, cfg.fields) == ("My Test!", FORM["prompt"], FORM["answers"])
    assert "Set OPENAI_API_KEY first" in ui("GET", "/benchmark?b=my-test/benchmark.yaml")[1]


@pytest.mark.parametrize("changes, message", [
    ({"name": " "}, "give the benchmark a name"),
    ({"csv": ""}, "choose a CSV"),
    ({"csv": "text,total,day\na,five,\n"}, "example 1, total"),
    ({"csv": "text,total,day\na,5\n"}, "record 1"),
    ({"prompt": "Hello"}, "doesn't include any of your data"),
    ({"prompt": "{{text}} {{total}}"}, "not an input"),
    ({"answers": {}}, "mark at least one"),
    ({"score": "exact"}, "mark only one answer"),
    ({"models": []}, "add at least one model"),
    ({"models": [{"model": "x", "input": "1"}]}, "both prices"),
    ({"models": [{"model": "x"}, {"model": "x"}]}, "share a name"),
])
def test_create_explains_mistakes_and_saves_nothing(ui, tmp_path, changes, message):
    status, body = submit(ui, **changes)
    assert status == 400 and message in body["error"]
    assert list(tmp_path.iterdir()) == []


def test_create_cannot_leave_the_folder(ui, tmp_path):
    assert submit(ui, name="../../evil")[1]["b"] == "evil/benchmark.yaml"
    assert ui("POST", "/create", body=json.dumps(FORM))[0] == 403
