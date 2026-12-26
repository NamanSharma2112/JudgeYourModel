"""Load and check the YAML file that describes one benchmark."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import yaml

from . import UserError

FIELD_TYPES = ("text", "exact", "number", "date")
SCORE_TYPES = ("exact", "field", "custom")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
SECRET_KEYS = {"api_key", "aws_secret_access_key", "aws_access_key_id", "vertex_credentials"}


@dataclass
class Model:
    model: str  # LiteLLM name, e.g. "openai/gpt-4o-mini"
    name: str  # label in the report
    api_base: str | None = None
    api_key_env: str | None = None
    params: dict = field(default_factory=dict)
    price: tuple[float, float] | None = None  # USD per million input, output tokens

    @property
    def destination(self) -> str | None:
        """Where examples are sent, or None if they stay on this machine."""
        base = self.api_base
        if self.model.startswith(("ollama/", "ollama_chat/")):
            if self.model.endswith("cloud"):  # Ollama's hosted models
                return "Ollama cloud"
            base = base or os.environ.get("OLLAMA_API_BASE") or "http://localhost:11434"
        if base:
            host = urlparse(base).hostname or base
            return None if host in LOCAL_HOSTS else host
        return self.model.split("/")[0] if "/" in self.model else "the model's provider"


@dataclass
class Config:
    path: Path
    name: str
    data: Path
    prompt: str
    models: list[Model]
    score: str
    fields: dict[str, str]  # field name -> comparison type
    expected: str | None  # CSV column holding the answer, for exact and custom
    function: str | None  # "scorers.py:my_function", for custom
    id_column: str | None
    timeout: float
    concurrency: int


def _take(raw: dict, allowed: set[str], where: str) -> None:
    unknown = set(raw) - allowed
    if unknown:
        raise UserError(f"{where}: unknown setting {', '.join(sorted(map(str, unknown)))}. "
                        f"Allowed: {', '.join(sorted(allowed))}.")


def _mapping(value, where: str) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise UserError(f"{where} must be a mapping of settings.")
    return value


def _no_secrets(raw: dict, where: str) -> None:
    if SECRET_KEYS & set(raw):
        raise UserError(f"{where}: don't put keys in the config file. Set the provider's "
                        "environment variable, or name your own with api_key_env.")


def _model(raw, shared_params: dict) -> Model:
    if isinstance(raw, str):
        raw = {"model": raw}
    raw = _mapping(raw, "each entry in models")
    where = f"model {raw.get('model', '?')}"
    _no_secrets(raw, where)
    _take(raw, {"model", "name", "api_base", "api_key_env", "params", "price"}, where)
    if not raw.get("model"):
        raise UserError("every entry in models needs a 'model'.")
    own = _mapping(raw.get("params"), f"{where}: params")
    _no_secrets(own, where)
    # A model can drop a shared parameter by setting it to null.
    params = {k: v for k, v in {**shared_params, **own}.items() if v is not None}
    price = raw.get("price")
    if price is not None:
        price = _mapping(price, f"{where}: price")
        _take(price, {"input", "output"}, f"{where}: price")
        try:
            price = (float(price["input"]), float(price["output"]))
        except (KeyError, TypeError, ValueError):
            raise UserError(f"{where}: price needs 'input' and 'output', "
                            "in USD per million tokens.") from None
    return Model(raw["model"], str(raw.get("name") or raw["model"]), raw.get("api_base"),
                 raw.get("api_key_env"), params, price)


def load_config(path: Path) -> Config:
    path = Path(path).resolve()
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise UserError(f"can't read {path}: {e.strerror}") from None
    except yaml.YAMLError as e:
        raise UserError(f"{path.name} is not valid YAML: {e}") from None
    raw = _mapping(raw, path.name)
    _take(raw, {"name", "data", "prompt", "models", "params", "score", "id_column",
                "timeout", "concurrency"}, path.name)
    for key in ("data", "prompt", "models"):
        if not raw.get(key):
            raise UserError(f"{path.name}: '{key}' is missing.")

    score = raw.get("score") or "exact"
    score = {"type": score} if isinstance(score, str) else _mapping(score, "score")
    _take(score, {"type", "fields", "expected", "function"}, "score")
    kind = score.get("type", "exact")
    if kind not in SCORE_TYPES:
        raise UserError(f"score type must be one of {', '.join(SCORE_TYPES)}, not {kind!r}.")
    fields = score.get("fields") or {}
    if isinstance(fields, list):
        fields = {name: "text" for name in fields}
    if kind == "field" and not fields:
        raise UserError("score type 'field' needs 'fields', e.g. {total: number}.")
    if kind != "field" and fields:
        raise UserError(f"'fields' only applies to score type 'field', not {kind!r}.")
    for name, type_ in fields.items():
        if type_ not in FIELD_TYPES:
            raise UserError(f"field {name}: type must be one of {', '.join(FIELD_TYPES)}, "
                            f"not {type_!r}.")
    if (kind == "custom") != bool(score.get("function")):
        raise UserError("score type 'custom' and 'function: file.py:name' go together.")

    params = _mapping(raw.get("params"), "params")
    _no_secrets(params, "params")
    if not isinstance(raw["models"], list):
        raise UserError("'models' must be a list.")
    models = [_model(m, params) for m in raw["models"]]
    names = [m.name for m in models]
    if len(set(names)) < len(names):
        raise UserError("two models share a name. Give each its own 'name'.")
    try:
        timeout, concurrency = float(raw.get("timeout", 120)), int(raw.get("concurrency", 1))
    except (TypeError, ValueError):
        raise UserError("timeout and concurrency must be numbers.") from None
    if timeout <= 0 or concurrency < 1:
        raise UserError("timeout must be above 0 and concurrency at least 1.")

    return Config(path, str(raw.get("name") or path.stem), path.parent / raw["data"],
                  raw["prompt"], models, kind, fields, score.get("expected"),
                  score.get("function"), raw.get("id_column"), timeout, concurrency)
