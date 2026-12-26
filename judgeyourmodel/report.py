"""Build the one-file HTML report. It loads nothing from the network."""

import os
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, PackageLoader

from .config import Config
from .data import Example, label_conflicts
from .scoring import Score
from .store import Answer
from .summary import Summary, verdict


def money(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value == 0:
        return "$0"
    return f"${value:,.2f}" if value >= 0.1 else f"${value:.2g}"


def seconds(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.1f} s" if value >= 1 else f"{value * 1000:.0f} ms"


def percent(value: float) -> str:
    return f"{100 * value:.0f}%"


def _failures(cfg: Config, examples: list[Example], answers: dict, scores: dict, out: Path):
    """Examples at least one model missed, those missed by most models first."""
    cases = []
    for i, e in enumerate(examples):
        results = [{"name": m.name, "answer": answers[m.name][e.id], "score": scores[m.name][i]}
                   for m in cfg.models]
        missed = [n for n, r in enumerate(results) if not r["score"].passed]
        if missed:
            cases.append({
                "example": e, "results": results, "missed": missed,
                "image": os.path.relpath(e.image, out.parent) if e.image else None,
                "inputs": {k: v for k, v in e.inputs.items() if k not in ("filename", cfg.id_column)}})
    return sorted(cases, key=lambda c: -len(c["missed"]))


def write_report(cfg: Config, examples: list[Example], answers: dict[str, dict[str, Answer]],
                 scores: dict[str, list[Score]], summaries: list[Summary], out: Path) -> None:
    env = Environment(loader=PackageLoader("judgeyourmodel"), autoescape=True,
                      trim_blocks=True, lstrip_blocks=True)
    env.filters.update(money=money, seconds=seconds, percent=percent)
    ranked = sorted(summaries, key=lambda s: (-s.passed, -s.mean_score))
    headline, support = verdict(summaries, scores)
    latencies = [s.latency for s in ranked if s.latency is not None]
    costs = [s.cost_per_1k for s in ranked if s.cost_per_1k is not None]
    html = env.get_template("report.html.j2").render(
        cfg=cfg, n=len(examples), ranked=ranked, headline=headline, support=support,
        max_latency=max(latencies, default=0), min_latency=min(latencies, default=0),
        max_cost=max(costs, default=0), min_cost=min(costs, default=0),
        failures=_failures(cfg, examples, answers, scores, out),
        conflicts=label_conflicts(examples), date=datetime.now().strftime("%-d %B %Y")
        if os.name != "nt" else datetime.now().strftime("%d %B %Y"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
