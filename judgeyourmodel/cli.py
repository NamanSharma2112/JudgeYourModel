"""The `jym` command."""

from pathlib import Path

import typer

from . import UserError
from .config import Config, load_config
from .data import label_conflicts, load_examples

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="Benchmark LLMs on your own data, on your own machine.")
ConfigArg = typer.Argument(..., help="The YAML file describing the benchmark.")
OutOption = typer.Option(None, "--out", "-o", help="Report path. Default: report.html beside the config.")


def _announce(cfg: Config, count: int) -> None:
    typer.echo(f"{cfg.name}: {count} examples, {len(cfg.models)} models")
    for m in cfg.models:
        where = f"examples are sent to {m.destination}" if m.destination else "stays on this machine"
        typer.echo(f"  {m.name}: {where}")


def _benchmark(path: Path, out: Path | None, limit: int | None, refresh: bool,
               cached_only: bool) -> None:
    cfg = load_config(path)
    examples = load_examples(cfg)[:limit]
    # Imported late: LiteLLM takes a couple of seconds, and --help shouldn't.
    from .report import money, percent, seconds, write_report
    from .runner import run
    from .scoring import check_labels, make_scorer
    from .store import Store
    from .summary import summarise, verdict

    scorer = make_scorer(cfg)
    check_labels(cfg, examples)
    if not cached_only:
        _announce(cfg, len(examples))
    for ids in label_conflicts(examples):
        typer.secho(f"Warning: examples {', '.join(ids)} have the same input but different "
                    "expected answers.", fg="yellow", err=True)

    done = {m.name: 0 for m in cfg.models}

    def progress(model, example, answer, cached):
        done[model.name] += 1
        if answer.error:
            typer.secho(f"  {model.name}, example {example.id}: {answer.error}", fg="red", err=True)
        elif not cached:
            typer.echo(f"  {model.name} {done[model.name]}/{len(examples)} "
                       f"({seconds(answer.latency)})")

    store = Store(cfg.path.parent / ".jym" / "answers.db")
    try:
        answers = run(cfg, examples, store, refresh=refresh, cached_only=cached_only,
                      on_answer=progress)
    finally:
        store.close()

    scores = {name: [scorer(e, by_id[e.id]) for e in examples] for name, by_id in answers.items()}
    summaries = [summarise(cfg, m, [answers[m.name][e.id] for e in examples], scores[m.name])
                 for m in cfg.models]
    out = (out or cfg.path.parent / "report.html").resolve()
    write_report(cfg, examples, answers, out)

    width = max(len(s.model.name) for s in summaries)
    typer.echo(f"\n{'':{width}}  {'right':>9}  {'95% range':>10}  {'median':>7}  {'$/1,000':>8}  errors")
    for s in sorted(summaries, key=lambda s: (-s.passed, -s.mean_score)):
        typer.echo(f"{s.model.name:{width}}  {f'{s.passed}/{s.n}':>9}  "
                   f"{percent(s.low) + '-' + percent(s.high):>10}  {seconds(s.latency):>7}  "
                   f"{money(s.cost_per_1k):>8}  {s.errors:>6}")
    typer.echo("\n" + ". ".join(x.rstrip(".") for x in verdict(summaries, scores) if x) + ".")
    typer.echo(f"Report: {out}")


def _guard(*args) -> None:
    try:
        _benchmark(*args)
    except UserError as e:
        typer.secho(f"Error: {e}", fg="red", err=True)
        raise typer.Exit(1) from None


@app.command()
def run(config: Path = ConfigArg, out: Path = OutOption,
        limit: int = typer.Option(None, min=1, help="Only use the first N examples."),
        refresh: bool = typer.Option(False, help="Ask again instead of reusing saved answers.")):
    """Run every example through every model, then write the report."""
    _guard(config, out, limit, refresh, False)


@app.command()
def report(config: Path = ConfigArg, out: Path = OutOption,
           limit: int = typer.Option(None, min=1, help="Only use the first N examples.")):
    """Re-score saved answers and rewrite the report. Calls no models."""
    _guard(config, out, limit, False, True)


@app.command()
def ui(path: Path = typer.Argument(Path("."), exists=True, help="A config, or a folder of them."),
       port: int = typer.Option(8484, help="Port on this machine."),
       open_browser: bool = typer.Option(True, "--open/--no-open", help="Open the browser.")):
    """Run benchmarks and read reports in your browser. Only this machine can connect."""
    from .server import make_server

    try:
        server = make_server(path, port)
    except OSError as e:
        typer.secho(f"Error: can't use port {port}: {e.strerror}. Try --port.", fg="red", err=True)
        raise typer.Exit(1) from None
    url = f"http://127.0.0.1:{server.server_port}"
    typer.echo(f"JudgeYourModel is at {url}. Press Ctrl+C to stop.")
    if open_browser:
        typer.launch(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    app()
