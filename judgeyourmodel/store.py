"""SQLite cache of model answers, so re-scoring never pays for the same call twice."""

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import Model


@dataclass
class Answer:
    output: str = ""
    latency: float | None = None  # seconds, successful attempt only
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float | None = None  # USD from LiteLLM's price list; None if it has no price
    truncated: bool = False
    error: str | None = None


def cache_key(model: Model, messages: list[dict]) -> str:
    """Anything that can change the answer is part of the key. Keys are never stored."""
    parts = [model.model, model.api_base, model.params, messages]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS answers (
            key TEXT PRIMARY KEY, model TEXT NOT NULL, answer TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")

    def get(self, key: str) -> Answer | None:
        row = self.db.execute("SELECT answer FROM answers WHERE key = ?", (key,)).fetchone()
        return Answer(**json.loads(row[0])) if row else None

    def put(self, key: str, model: Model, answer: Answer) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO answers (key, model, answer) VALUES (?,?,?)",
                            (key, model.model, json.dumps(asdict(answer))))

    def close(self) -> None:
        self.db.close()
