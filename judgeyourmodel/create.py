"""Turn the "New benchmark" form into a folder holding a CSV and its YAML file."""

import csv
import io
import re
import shutil
import tempfile
from pathlib import Path

import litellm
import yaml

from . import UserError
from .config import Config, load_config
from .data import build_messages, load_examples
from .scoring import check_labels

PROVIDERS = ("openai", "anthropic", "gemini", "mistral", "deepseek", "xai", "groq")


class _Yaml(yaml.SafeDumper):
    pass


# Write multi-line prompts as readable blocks.
_Yaml.add_representer(str, lambda dumper, text: dumper.represent_scalar(
    "tag:yaml.org,2002:str", text, style="|" if "\n" in text else None))


def model_names() -> list[str]:
    """Chat models with a known price, as suggestions. Any other name works too."""
    names = set()
    for name, info in litellm.model_cost.items():
        provider = info.get("litellm_provider")
        if provider in PROVIDERS and info.get("mode") == "chat" and not name.startswith("ft:"):
            names.add(name if name.startswith(provider + "/") else f"{provider}/{name}")
    return sorted(names)


def missing_keys(cfg: Config) -> list[str]:
    """Environment variables the hosted models need and don't have."""
    missing = set()
    for m in cfg.models:
        if m.destination and not m.api_base and not m.api_key_env:
            missing.update(litellm.validate_environment(m.model)["missing_keys"])
    return sorted(missing)


def preview(text: str) -> dict:
    reader = csv.reader(io.StringIO(text.removeprefix("\ufeff")))
    try:
        rows = [r for r in reader if r]
    except csv.Error as e:
        raise UserError(f"that file isn't a readable CSV: {e}") from None
    if len(rows) < 2:
        raise UserError("that CSV needs a header row and at least one example.")
    columns = rows[0]
    if any(not c.strip() for c in columns) or len(set(columns)) < len(columns):
        raise UserError("every column needs its own name in the first row.")
    return {"columns": columns, "rows": rows[1:4], "count": len(rows) - 1}


def _text(form: dict, key: str, message: str) -> str:
    value = form.get(key)
    if not isinstance(value, str) or not value.strip():
        raise UserError(message)
    return value


def _model(raw) -> dict:
    if not isinstance(raw, dict):
        raise UserError("each model must be a set of fields.")
    entry = {"model": _text(raw, "model", "every model needs a name.").strip()}
    for key in ("name", "api_base"):
        if raw.get(key):
            entry[key] = str(raw[key]).strip()
    if raw.get("input") or raw.get("output"):
        entry["price"] = {"input": raw.get("input"), "output": raw.get("output")}
        try:
            entry["price"] = {k: float(v) for k, v in entry["price"].items()}
        except (TypeError, ValueError):
            raise UserError(f"{entry['model']}: enter both prices as numbers, "
                            "or leave both empty.") from None
    return entry


def create(root: Path, form: dict) -> str:
    """Check the form, save it in a new folder under root, and return the config's path."""
    name = _text(form, "name", "give the benchmark a name.").strip()
    text = _text(form, "csv", "choose a CSV file.")
    prompt = _text(form, "prompt", "write a prompt.")
    answers, models = form.get("answers"), form.get("models")
    if not isinstance(answers, dict) or not answers:
        raise UserError("mark at least one column as an answer.")
    if not isinstance(models, list) or not models:
        raise UserError("add at least one model.")
    if form.get("score") == "field":
        score = {"type": "field", "fields": answers}
    elif len(answers) == 1:
        score = {"type": "exact", "expected": next(iter(answers))}
    else:
        raise UserError("to compare the whole reply, mark only one answer column.")
    inputs = [c for c in preview(text)["columns"] if c not in answers]
    if not any(re.search(r"\{\{\s*" + re.escape(c) + r"\s*\}\}", prompt) for c in inputs):
        raise UserError("the prompt doesn't include any of your data. Insert a column, such as "
                        f"{{{{{inputs[0]}}}}}." if inputs else
                        "every column is marked as an answer. Leave at least one as input.")
    config = {"name": name, "data": "examples.csv", "prompt": prompt.replace("\r\n", "\n"),
              "score": score, "models": [_model(m) for m in models]}

    # Build it out of sight, so a mistake leaves nothing behind.
    draft = Path(tempfile.mkdtemp(prefix=".jym-new-", dir=root))
    try:
        (draft / "examples.csv").write_text(text, encoding="utf-8", newline="")
        path = draft / "benchmark.yaml"
        path.write_text(yaml.dump(config, Dumper=_Yaml, sort_keys=False, allow_unicode=True),
                        encoding="utf-8")
        cfg = load_config(path)
        examples = load_examples(cfg)
        check_labels(cfg, examples)
        for example in examples:
            build_messages(cfg.prompt, example)
        draft.chmod(0o755)
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "benchmark"
        folder, n = root / slug, 2
        while folder.exists():
            folder, n = root / f"{slug}-{n}", n + 1
        draft.rename(folder)
    except BaseException:
        shutil.rmtree(draft, ignore_errors=True)
        raise
    return f"{folder.name}/benchmark.yaml"
