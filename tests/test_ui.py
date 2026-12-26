"""Drives `jym ui` over HTTP, against the small model server from conftest."""

import http.client
import json
import threading
import time
from pathlib import Path

import pytest

from judgeyourmodel.server import find_benchmarks, make_server


@pytest.fixture
def ui(tmp_path):
    httpd = make_server(tmp_path, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def ask(method, path, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", httpd.server_port)
        connection.request(method, path, headers=headers or {})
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
    status, html = ui("GET", "/")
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
    assert "8 calls failed" in ui("GET", "/")[1]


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
