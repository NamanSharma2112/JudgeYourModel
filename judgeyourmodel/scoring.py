"""Decide whether an answer is right."""

import importlib.util
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Callable

from . import UserError
from .config import Config
from .data import Example
from .store import Answer

DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y",
                "%d-%b-%Y", "%Y-%m-%dT%H:%M:%S")


@dataclass
class Score:
    value: float  # 0 to 1
    note: str = ""  # why it isn't 1
    got: dict[str, str] = field(default_factory=dict)  # field scoring: parsed values
    wrong: list[str] = field(default_factory=list)  # field scoring: fields that don't match

    @property
    def passed(self) -> bool:
        return self.value >= 1


def _text(value: str) -> str:
    return " ".join(value.split()).casefold()


def _number(value: str) -> Decimal | None:
    """'$1,234.50' -> 1234.5. Strict: '543 billion' is not 543."""
    bare = re.sub(r"^(-?)\s*(?:[A-Z]{3}|[$€£¥₹])?\s*|\s*(?:[A-Z]{3}|[$€£¥₹])?$", r"\1",
                  value.strip())
    if not re.fullmatch(r"-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?", bare):
        return None
    try:
        return Decimal(bare.replace(",", ""))
    except InvalidOperation:
        return None


def _date(value: str):
    """Formats like 03/04/2026 are not accepted: day and month can't be told apart."""
    clean = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", value.replace(",", " "))
    clean = " ".join(clean.split())
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(clean, fmt).date()
        except ValueError:
            pass
    return None


def field_matches(kind: str, expected: str, got: str) -> bool:
    if kind == "exact":
        return expected.strip() == got.strip()
    if not expected.strip() or not got.strip():
        return expected.strip() == got.strip()
    parse = {"text": _text, "number": _number, "date": _date}[kind]
    want = parse(expected)
    if want is None:
        raise UserError(f"expected value {expected!r} is not a valid {kind}. Fix the label"
                        + (" (write dates as YYYY-MM-DD)." if kind == "date" else "."))
    return want == parse(got)


def check_labels(cfg: Config, examples: list[Example]) -> None:
    """Find expected values that can't be compared, before any model is called."""
    for e in examples:
        for name, kind in cfg.fields.items():
            try:
                field_matches(kind, e.expected[name], e.expected[name])
            except UserError as error:
                raise UserError(f"example {e.id}, {name}: {error}") from None


def find_json(text: str) -> dict | None:
    """The first JSON object in the text, so fences and chatter around it are fine."""
    decoder = json.JSONDecoder(parse_float=str, parse_int=str)
    for match in re.finditer(r"\{", text):
        try:
            value, _ = decoder.raw_decode(text, match.start())
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _as_text(value) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def score_fields(fields: dict[str, str], expected: dict[str, str], output: str) -> Score:
    parsed = find_json(output)
    if parsed is None:
        return Score(0, "no JSON object in the answer", {}, list(fields))
    got = {f: _as_text(parsed.get(f)) for f in fields}
    wrong = [f for f, kind in fields.items() if not field_matches(kind, expected[f], got[f])]
    note = f"wrong: {', '.join(wrong)}" if wrong else ""
    return Score(1 - len(wrong) / len(fields), note, got, wrong)


def _load_function(cfg: Config) -> Callable:
    file, _, name = cfg.function.rpartition(":")
    path = cfg.path.parent / file
    if not file or not path.is_file():
        raise UserError(f"custom scorer not found: {cfg.function} (use file.py:function)")
    spec = importlib.util.spec_from_file_location("jym_custom_scorer", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not callable(getattr(module, name, None)):
        raise UserError(f"{file} has no function {name!r}")
    return getattr(module, name)


def make_scorer(cfg: Config) -> Callable[[Example, Answer], Score]:
    custom = _load_function(cfg) if cfg.score == "custom" else None

    def score(example: Example, answer: Answer) -> Score:
        if answer.error:
            return Score(0, answer.error, {}, list(cfg.fields))
        if cfg.score == "field":
            result = score_fields(cfg.fields, example.expected, answer.output)
        elif cfg.score == "exact":
            same = answer.output.strip() == example.expected.strip()
            result = Score(float(same), "" if same else "doesn't match")
        else:
            try:
                value = float(custom(answer.output, example.expected, example.inputs))
            except Exception as e:
                raise UserError(f"custom scorer failed on example {example.id}: "
                                f"{type(e).__name__}: {e}") from e
            if not 0 <= value <= 1:
                raise UserError(f"custom scorer returned {value} on example {example.id}; "
                                "it must be True, False or between 0 and 1.")
            result = Score(value, "" if value >= 1 else f"scored {value:.2f}")
        if answer.truncated and not result.passed:
            result.note += " (cut off at the token limit)"
        return result

    return score
