"""Build the HTML report. It is one file and loads nothing from the network."""

import os
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Callable

from jinja2 import Environment, PackageLoader

from .config import Config
from .data import Example, label_conflicts
from .scoring import Score, make_scorer
from .store import Answer
from .summary import summarise, verdict

STATIC = Path(__file__).parent / "static"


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


def page(template: str, **values) -> str:
    env = Environment(loader=PackageLoader("judgeyourmodel"), autoescape=True,
                      trim_blocks=True, lstrip_blocks=True)
    env.filters.update(money=money, seconds=seconds, percent=percent)
    return env.get_template(template).render(
        ui_css=(STATIC / "ui.css").read_text("utf-8"),
        panel_js=(STATIC / "panel.js").read_text("utf-8"), **values)


def panel_data(cfg: Config, examples: list[Example], answers: dict[str, dict[str, Answer]]) -> dict:
    """What the scan panel draws. Works part-way through a run too."""
    scorer = make_scorer(cfg)
    models = []
    for m in cfg.models:
        got = answers[m.name]
        scores = [scorer(e, got[e.id]) if e.id in got else None for e in examples]
        times = [a.latency for a in got.values() if a.latency is not None]
        misses = {f: sum(f in s.wrong for s in scores if s) for f in cfg.fields}
        weak = max(misses, key=misses.get, default="")
        models.append({"name": m.name, "latency": median(times) if times else None,
                       "weak": weak if misses.get(weak) else "",
                       "cells": [s and {"v": round(s.value, 3), "note": s.note} for s in scores]})
    return {"examples": [e.id for e in examples], "models": models}


def _failures(cfg: Config, examples: list[Example], answers: dict, scores: dict,
              image: Callable[[Example], str]) -> list[dict]:
    """Examples at least one model missed, those missed by most models first."""
    cases = []
    for i, e in enumerate(examples):
        results = [{"name": m.name, "answer": answers[m.name][e.id], "score": scores[m.name][i]}
                   for m in cfg.models]
        missed = [n for n, r in enumerate(results) if not r["score"].passed]
        if missed:
            cases.append({
                "index": i, "example": e, "results": results, "missed": missed,
                "image": image(e) if e.image else None,
                "inputs": {k: v for k, v in e.inputs.items()
                           if k not in ("filename", cfg.id_column)}})
    return sorted(cases, key=lambda c: -len(c["missed"]))


def render_report(cfg: Config, examples: list[Example], answers: dict[str, dict[str, Answer]],
                  image: Callable[[Example], str], live: str | None = None,
                  missing: list[str] | None = None) -> str:
    """`live` is the benchmark's name in `jym ui`, which adds the run controls."""
    shared = {"cfg": cfg, "n": len(examples), "live": live, "missing": missing or [],
              "panel": panel_data(cfg, examples, answers),
              "sent_to": sorted({m.destination for m in cfg.models if m.destination}),
              "conflicts": label_conflicts(examples),
              "date": f"{datetime.now().day} {datetime.now():%B %Y}"}
    if any(len(answers[m.name]) < len(examples) for m in cfg.models):
        return page("report.html.j2", ranked=[], **shared)
    scorer = make_scorer(cfg)
    scores = {m.name: [scorer(e, answers[m.name][e.id]) for e in examples] for m in cfg.models}
    summaries = [summarise(cfg, m, [answers[m.name][e.id] for e in examples], scores[m.name])
                 for m in cfg.models]
    headline, support = verdict(summaries, scores)
    latencies = [s.latency for s in summaries if s.latency is not None]
    costs = [s.cost_per_1k for s in summaries if s.cost_per_1k is not None]
    return page(
        "report.html.j2", ranked=sorted(summaries, key=lambda s: (-s.passed, -s.mean_score)),
        headline=headline, support=support, hue={m.name: i for i, m in enumerate(cfg.models)},
        max_latency=max(latencies, default=0), min_latency=min(latencies, default=0),
        max_cost=max(costs, default=0), min_cost=min(costs, default=0),
        failures=_failures(cfg, examples, answers, scores, image), **shared)


def write_report(cfg: Config, examples: list[Example], answers: dict[str, dict[str, Answer]],
                 out: Path) -> None:
    html = render_report(cfg, examples, answers,
                         image=lambda e: Path(os.path.relpath(e.image, out.parent)).as_posix())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
