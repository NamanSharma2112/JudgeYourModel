"""Runs the real CLI and LiteLLM against a small OpenAI-compatible server."""

import json

import litellm
import pytest
from typer.testing import CliRunner

from judgeyourmodel.cli import app
from judgeyourmodel.config import Model
from judgeyourmodel.runner import call_model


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
