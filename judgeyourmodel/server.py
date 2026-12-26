"""`jym ui`: run benchmarks and read reports in the browser, served from this machine only."""

import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import yaml

from . import UserError
from .config import load_config
from .create import create, missing_keys, model_names, preview
from .data import load_examples
from .report import page, render_report
from .runner import run
from .scoring import check_labels, make_scorer
from .store import Store

MAX_BODY = 60_000_000  # a 20 MB CSV, escaped as JSON
SKIP = {"node_modules", "venv", "__pycache__"}


def find_benchmarks(root: Path) -> dict[str, Path]:
    """Every YAML file under root that looks like a benchmark, by relative path."""
    if root.is_file():
        return {root.name: root}
    found = {}
    for path in sorted(p for ext in ("*.yaml", "*.yml") for p in root.rglob(ext)):
        parts = path.relative_to(root).parts
        if any(p.startswith(".") or p in SKIP for p in parts):
            continue
        try:
            raw = yaml.safe_load(path.read_text("utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            continue
        if isinstance(raw, dict) and {"data", "prompt", "models"} <= set(raw):
            found["/".join(parts)] = path
    return found


class Stopped(Exception):
    pass


class Job:
    """One benchmark run, in a background thread."""

    def __init__(self, path: Path, refresh: bool):
        self.cfg = load_config(path)
        self.examples = load_examples(self.cfg)
        self.scorer = make_scorer(self.cfg)
        check_labels(self.cfg, self.examples)
        self.refresh = refresh
        self.position = {e.id: i for i, e in enumerate(self.examples)}
        self.cells = {m.name: [None] * len(self.examples) for m in self.cfg.models}
        self.answers = None
        self.now = self.error = ""
        self.stop = False
        self.thread = threading.Thread(target=self._work, daemon=True)

    @property
    def running(self) -> bool:
        return self.thread.is_alive()

    def _on_answer(self, model, example, answer, cached) -> None:
        score = self.scorer(example, answer)
        self.cells[model.name][self.position[example.id]] = {"v": score.value, "note": score.note}
        self.now = f"{model.name}, {example.id}"
        if self.stop:
            raise Stopped

    def _work(self) -> None:
        store = Store(self.cfg.path.parent / ".jym" / "answers.db")
        try:
            self.answers = run(self.cfg, self.examples, store, refresh=self.refresh,
                               on_answer=self._on_answer)
        except Stopped:
            self.error = "Stopped. Answers so far are saved, so the next run picks up from here."
        except UserError as e:
            self.error = str(e)
        except Exception as e:  # shown in the browser, not lost in a thread
            self.error = f"{type(e).__name__}: {e}"
        finally:
            store.close()

    def progress(self) -> dict:
        return {"running": self.running, "now": self.now, "error": self.error,
                "models": [{"cells": self.cells[m.name]} for m in self.cfg.models]}


class App:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    def start(self, name: str, path: Path, refresh: bool) -> None:
        with self.lock:
            if any(job.running for job in self.jobs.values()):
                raise UserError("a benchmark is already running. Wait for it, or stop it first.")
            job = self.jobs[name] = Job(path, refresh)
            job.thread.start()

    def benchmark_page(self, name: str, path: Path) -> str:
        cfg = load_config(path)
        examples = load_examples(cfg)
        job = self.jobs.get(name)
        answers = job.answers if job and job.cfg == cfg and job.examples == examples else None
        if not answers:  # failed calls are only in memory; everything else is in the cache
            store = Store(cfg.path.parent / ".jym" / "answers.db")
            try:
                answers = run(cfg, examples, store, cached_only=True, partial=True)
            finally:
                store.close()
        return render_report(cfg, examples, answers, live=name,
                             missing=missing_keys(cfg),
                             image=lambda e: f"/image?b={quote(name)}&id={quote(e.id)}")

    def home_page(self, found: dict[str, Path]) -> str:
        cards = []
        for name, path in found.items():
            try:
                cfg = load_config(path)
                cards.append({"file": name, "name": cfg.name, "models": [m.name for m in cfg.models],
                              "count": len(load_examples(cfg)), "score": cfg.score, "error": ""})
            except UserError as e:
                cards.append({"file": name, "name": path.stem, "error": str(e)})
        return page("home.html.j2", cards=cards, root=str(self.root), can_create=self.root.is_dir())


def make_server(root: Path, port: int) -> ThreadingHTTPServer:
    app = App(root)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: str | bytes, kind="text/html; charset=utf-8", status=200) -> None:
            data = body.encode() if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data)

        def _json(self, value, status=200) -> None:
            self._send(json.dumps(value), "application/json", status)

        def _form(self) -> dict:
            try:
                size = int(self.headers.get("Content-Length", ""))
            except ValueError:
                size = -1
            if not 0 <= size <= MAX_BODY:
                self.close_connection = True
                raise UserError("that is too large. Use a smaller sample.")
            try:
                form = json.loads(self.rfile.read(size))
            except ValueError:
                form = None
            if not isinstance(form, dict):
                raise UserError("the form could not be read.")
            return form

        def _handle(self, post: bool) -> None:
            # Other websites must not read results or start paid runs: refuse foreign host
            # names (DNS rebinding) and POSTs without a header that forms can't send.
            host = urlparse(f"//{self.headers.get('Host', '')}").hostname
            if host not in ("127.0.0.1", "localhost"):
                return self._send("Forbidden", status=403)
            if post and self.headers.get("X-JYM") != "1":
                return self._send("Forbidden", status=403)
            url = urlparse(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            name = query.get("b", "")
            job = app.jobs.get(name)
            if url.path == "/progress":
                return self._json(job.progress() if job else {"running": False})
            if post and url.path == "/stop":
                if job:
                    job.stop = True
                return self._json({})
            if post and url.path == "/columns":
                return self._json(preview(str(self._form().get("csv", ""))))
            if url.path in ("/new", "/create") and not app.root.is_dir():
                raise UserError("jym ui was opened on one file. Open it on a folder to add more.")
            if post and url.path == "/create":
                return self._json({"b": create(app.root, self._form())})
            if url.path == "/new" and not post:
                return self._send(page("new.html.j2", root=str(app.root), models=model_names()))
            found = find_benchmarks(app.root)
            if url.path == "/" and not post:
                if app.root.is_file() and found:
                    return self._send(app.benchmark_page(*next(iter(found.items()))))
                return self._send(app.home_page(found))
            if name not in found:
                return self._send(page("home.html.j2", cards=[], root=str(app.root), can_create=app.root.is_dir()), status=404)
            if post and url.path == "/run":
                app.start(name, found[name], query.get("refresh") == "1")
                return self._json({})
            if url.path == "/image":
                for e in load_examples(load_config(found[name])):
                    if e.id == query.get("id") and e.image:
                        return self._send(e.image.read_bytes(),
                                          mimetypes.guess_type(e.image.name)[0] or "image/png")
            if url.path == "/benchmark" and not post:
                return self._send(app.benchmark_page(name, found[name]))
            self._send("Not found", status=404)

        def _guarded(self, post: bool) -> None:
            try:
                self._handle(post)
            except UserError as e:
                if post:
                    self._json({"error": str(e)}, 400)
                else:
                    self._send(page("home.html.j2", cards=[], root=str(app.root), can_create=app.root.is_dir(), error=str(e)),
                               status=400)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser navigated away

        def do_GET(self):
            self._guarded(False)

        def do_POST(self):
            self._guarded(True)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
