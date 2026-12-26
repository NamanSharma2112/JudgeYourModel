"""Accuracy, latency and cost per model, and how far the sample size can be trusted."""

from dataclasses import dataclass
from math import comb, sqrt
from statistics import mean, median

from .config import Config, Model
from .scoring import Score
from .store import Answer

Z = 1.96  # 95%


@dataclass
class Summary:
    model: Model
    n: int
    passed: int
    low: float  # 95% interval for accuracy
    high: float
    mean_score: float
    latency: float | None  # median seconds
    latency_p95: float | None
    cost_per_1k: float | None  # USD per 1,000 examples
    errors: int
    truncated: int
    field_accuracy: dict[str, float]

    @property
    def accuracy(self) -> float:
        return self.passed / self.n


def wilson(passed: int, n: int) -> tuple[float, float]:
    """95% interval for a proportion; behaves at small n and at 0% or 100%."""
    p = passed / n
    centre = p + Z * Z / (2 * n)
    spread = Z * sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    scale = 1 + Z * Z / n
    return max(0.0, (centre - spread) / scale), min(1.0, (centre + spread) / scale)


def paired_p_value(a: list[bool], b: list[bool]) -> float:
    """Exact McNemar test: could two models graded on the same examples be equally good?"""
    only_a = sum(x and not y for x, y in zip(a, b))
    only_b = sum(y and not x for x, y in zip(a, b))
    n = only_a + only_b
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(only_a, only_b) + 1)) / 2**n
    return min(1.0, 2 * tail)


def answer_cost(model: Model, answer: Answer) -> float | None:
    """A price in the config wins, then LiteLLM's. A local model has no API cost."""
    if model.price:
        return (answer.tokens_in * model.price[0] + answer.tokens_out * model.price[1]) / 1e6
    if model.destination is None:
        return 0.0
    return answer.cost


def summarise(cfg: Config, model: Model, answers: list[Answer], scores: list[Score]) -> Summary:
    n, passed = len(scores), sum(s.passed for s in scores)
    ok = [a for a in answers if not a.error]
    times = sorted(a.latency for a in ok)
    costs = [answer_cost(model, a) for a in ok]
    known = costs and all(c is not None for c in costs)
    return Summary(
        model, n, passed, *wilson(passed, n), mean(s.value for s in scores),
        median(times) if times else None,
        times[max(0, -(-95 * len(times) // 100) - 1)] if times else None,
        1000 * mean(costs) if known else None,
        n - len(ok), sum(a.truncated for a in ok),
        {f: sum(f not in s.wrong for s in scores) / n for f in cfg.fields})


def verdict(summaries: list[Summary], scores: dict[str, list[Score]]) -> tuple[str, str]:
    """A headline and one supporting sentence that don't claim more than the data shows."""
    ranked = sorted(summaries, key=lambda s: (-s.passed, -s.mean_score))
    best, n = ranked[0], ranked[0].n
    if best.passed == 0:
        return "No model got a single example fully right", \
               "Check the prompt and the expected answers before comparing models."
    share = f"{best.passed} of {n}"
    if len(ranked) == 1:
        return f"{best.model.name} got {share} right", ""
    lead = [s.passed for s in scores[best.model.name]]
    close = [s.model.name for s in ranked[1:]
             if paired_p_value(lead, [x.passed for x in scores[s.model.name]]) >= 0.05]
    if not close:
        return f"{best.model.name} is the most accurate, with {share} right", \
               f"Its lead over every other model is larger than chance would explain on {n} examples."
    names = close[0] if len(close) == 1 else ", ".join(close[:-1]) + " and " + close[-1]
    if ranked[1].passed == best.passed:
        tied = sum(s.passed == best.passed for s in ranked)
        head = f"{tied} models tie for most accurate, with {share} right"
    else:
        head = f"{best.model.name} leads with {share} right, but it's too close to call"
    few = "1 example isn't" if n == 1 else f"{n} examples aren't"
    return head, f"{few} enough to separate {best.model.name} from {names}. Add more to settle it."
