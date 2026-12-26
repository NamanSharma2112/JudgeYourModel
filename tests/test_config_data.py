import json

import pytest

from judgeyourmodel import UserError
from judgeyourmodel.config import Model, load_config
from judgeyourmodel.data import build_messages, label_conflicts, load_examples

BASE = {"data": "d.csv", "prompt": "{{text}}", "models": ["openai/gpt-4o-mini"]}


def make(tmp_path, csv="text,expected\nhi,yes\n", **changes):
    (tmp_path / "d.csv").write_text(csv)
    (tmp_path / "b.yaml").write_text(json.dumps({**BASE, **changes}))
    return load_config(tmp_path / "b.yaml")


@pytest.mark.parametrize("changes, message", [
    ({"modles": []}, "unknown setting modles"),
    ({"models": [{"model": "x", "api_key": "sk"}]}, "don't put keys"),
    ({"params": {"api_key": "sk"}}, "don't put keys"),
    ({"models": ["x", "x"]}, "share a name"),
    ({"models": [{"model": "x", "price": {"input": 1}}]}, "price needs"),
    ({"score": "fuzzy"}, "score type must be"),
    ({"score": "field"}, "needs 'fields'"),
    ({"score": "custom"}, "go together"),
    ({"score": {"type": "field", "fields": {"a": "money"}}}, "field a: type"),
    ({"prompt": ""}, "'prompt' is missing"),
])
def test_config_mistakes_are_explained(tmp_path, changes, message):
    with pytest.raises(UserError, match=message):
        make(tmp_path, **changes)


def test_model_params_override_and_drop_shared_ones(tmp_path):
    cfg = make(tmp_path, params={"temperature": 0, "max_tokens": 5},
               models=[{"model": "x", "params": {"temperature": None, "max_tokens": 9}}])
    assert cfg.models[0].params == {"max_tokens": 9}


def test_destination_says_where_data_goes(monkeypatch):
    monkeypatch.delenv("OLLAMA_API_BASE", raising=False)
    assert Model("openai/gpt-4o-mini", "a").destination == "openai"
    assert Model("openai/x", "a", api_base="http://localhost:8000/v1").destination is None
    assert Model("openai/x", "a", api_base="https://llm.example.com").destination == "llm.example.com"
    assert Model("ollama/llama3.2", "a").destination is None
    assert Model("ollama/gpt-oss:120b-cloud", "a").destination == "Ollama cloud"
    monkeypatch.setenv("OLLAMA_API_BASE", "http://gpu.example.com:11434")
    assert Model("ollama/llama3.2", "a").destination == "gpu.example.com"


def test_prompt_cannot_see_the_answer(tmp_path):
    cfg = make(tmp_path, prompt="{{expected}}")
    with pytest.raises(UserError, match="not an input"):
        build_messages(cfg.prompt, load_examples(cfg)[0])


def test_braces_in_prompt_and_data_are_left_alone(tmp_path):
    cfg = make(tmp_path, csv='text,expected\n{{expected}},yes\n', prompt='{"a": 1} {{ text }}')
    messages = build_messages(cfg.prompt, load_examples(cfg)[0])
    assert messages[0]["content"] == '{"a": 1} {{expected}}'


def test_csv_problems(tmp_path):
    with pytest.raises(UserError, match="no column expected"):
        load_examples(make(tmp_path, csv="text,label\nhi,yes\n"))
    with pytest.raises(UserError, match="record 1"):
        load_examples(make(tmp_path, csv="text,expected\nhi, there,yes\n"))
    with pytest.raises(UserError, match="must be unique"):
        load_examples(make(tmp_path, csv="text,expected\nhi,yes\nhi,yes\n", id_column="text"))


def test_folder_with_text_and_image(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.txt").write_text("total 5")
    (docs / "b.png").write_bytes(b"\x89PNG")
    for stem in "ab":
        (docs / f"{stem}.expected.json").write_text('{"total": 5, "po": null}')
    cfg = make(tmp_path, data="docs", prompt="Read this.",
               score={"type": "field", "fields": {"total": "number", "po": "text"}})
    a, b = load_examples(cfg)
    assert (a.id, a.inputs["file"], a.expected) == ("a.txt", "total 5", {"total": "5", "po": ""})
    image = build_messages(cfg.prompt, b)[0]["content"][1]
    assert image["image_url"]["url"].startswith("data:image/png;base64,")

    (docs / "c.txt").write_text("no label")
    with pytest.raises(UserError, match="c.txt has no expected output"):
        load_examples(cfg)


def test_conflicting_labels_are_found(tmp_path):
    cfg = make(tmp_path, csv="text,expected\nhi,yes\nhi,no\nbye,no\n")
    assert label_conflicts(load_examples(cfg)) == [["1", "2"]]
