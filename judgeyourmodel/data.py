"""Turn a CSV, or a folder of files, into examples."""

import base64
import csv
import json
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path

from . import UserError
from .config import Config

IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
PLACEHOLDER = re.compile(r"\{\{\s*(.+?)\s*\}\}")


@dataclass
class Example:
    id: str
    inputs: dict[str, str]  # values the prompt can use
    expected: str | dict[str, str]
    image: Path | None = None


def _expected_from_json(text: str, cfg: Config, where: str) -> str | dict:
    try:
        value = json.loads(text)
    except json.JSONDecodeError as e:
        raise UserError(f"{where} is not valid JSON: {e}") from None
    if cfg.score != "field":
        return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if not isinstance(value, dict):
        raise UserError(f"{where} must be a JSON object of fields.")
    missing = [f for f in cfg.fields if f not in value]
    if missing:
        raise UserError(f"{where} has no {', '.join(missing)}. Use null for 'not present'.")
    return {f: "" if value[f] is None else str(value[f]) for f in cfg.fields}


def _load_csv(cfg: Config) -> list[Example]:
    with cfg.data.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        rows = list(reader)
    answers = list(cfg.fields) or [cfg.expected or "expected"]
    needed = answers + ([cfg.id_column] if cfg.id_column else [])
    missing = [c for c in needed if c not in columns]
    if missing:
        raise UserError(f"{cfg.data.name} has no column {', '.join(missing)}. "
                        f"Found: {', '.join(columns)}.")
    examples = []
    for n, row in enumerate(rows, 1):
        if None in row or None in row.values():
            raise UserError(f"{cfg.data.name}: record {n} doesn't have {len(columns)} "
                            "columns. Is a comma or quote unescaped?")
        examples.append(Example(
            id=row[cfg.id_column] if cfg.id_column else str(n),
            inputs={k: v for k, v in row.items() if k not in answers},
            expected={f: row[f] for f in cfg.fields} if cfg.fields else row[answers[0]],
        ))
    return examples


def _load_folder(cfg: Config) -> list[Example]:
    """Each input `x.ext` sits beside `x.expected.json` or `x.expected.txt`."""
    if cfg.expected or cfg.id_column:
        raise UserError("'expected' and 'id_column' name CSV columns; data is a folder.")
    examples = []
    for path in sorted(cfg.data.iterdir()):
        if not path.is_file() or path.name.startswith(".") or ".expected." in path.name:
            continue
        as_json = path.with_name(path.stem + ".expected.json")
        as_text = path.with_name(path.stem + ".expected.txt")
        if as_json.exists():
            expected = _expected_from_json(as_json.read_text("utf-8"), cfg, as_json.name)
        elif as_text.exists() and cfg.score != "field":
            expected = as_text.read_text("utf-8").strip()
        else:
            raise UserError(f"{path.name} has no expected output. Add {as_json.name}"
                            + ("." if cfg.score == "field" else f" or {as_text.name}."))
        inputs, image = {"filename": path.name}, None
        if path.suffix.lower() in IMAGES:
            image = path
        else:
            try:
                inputs["file"] = path.read_text("utf-8")
            except UnicodeDecodeError:
                raise UserError(f"{path.name} is neither text nor an image "
                                f"({', '.join(sorted(IMAGES))}). Convert it first.") from None
        examples.append(Example(path.name, inputs, expected, image))
    return examples


def load_examples(cfg: Config) -> list[Example]:
    if not cfg.data.exists():
        raise UserError(f"data not found: {cfg.data}")
    try:
        examples = _load_folder(cfg) if cfg.data.is_dir() else _load_csv(cfg)
    except UnicodeDecodeError:
        raise UserError(f"{cfg.data.name} is not UTF-8. Re-save it as UTF-8.") from None
    if not examples:
        raise UserError(f"no examples in {cfg.data}")
    ids = [e.id for e in examples]
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    if repeated:
        raise UserError(f"example ids must be unique. Repeated: {', '.join(repeated[:5])}")
    return examples


def build_messages(prompt: str, example: Example) -> list[dict]:
    """Fill {{column}} placeholders. Answer columns are not available, so they can't leak."""

    def fill(match: re.Match) -> str:
        name = match.group(1)
        if name not in example.inputs:
            raise UserError(f"the prompt uses {{{{{name}}}}}, which is not an input. "
                            f"Available: {', '.join(example.inputs)}.")
        return example.inputs[name]

    text = PLACEHOLDER.sub(fill, prompt)
    if not example.image:
        return [{"role": "user", "content": text}]
    mime = mimetypes.guess_type(example.image.name)[0] or "image/png"
    data = base64.b64encode(example.image.read_bytes()).decode()
    return [{"role": "user", "content": [
        {"type": "text", "text": text},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}},
    ]}]


def label_conflicts(examples: list[Example]) -> list[list[str]]:
    """Ids of examples with the same input but different answers: no model can get both right."""
    groups: dict[str, list[Example]] = {}
    for e in examples:
        inputs = {k: v for k, v in e.inputs.items() if k != "filename"}
        image = base64.b64encode(e.image.read_bytes()).decode() if e.image else ""
        groups.setdefault(json.dumps([inputs, image], sort_keys=True), []).append(e)
    return [[e.id for e in g] for g in groups.values()
            if any(e.expected != g[0].expected for e in g)]
