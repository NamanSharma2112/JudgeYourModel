"""Call every model on every example."""

import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

# Use the price list bundled with LiteLLM rather than fetching one at start-up.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm  # noqa: E402

from . import UserError  # noqa: E402
from .config import Config, Model  # noqa: E402
from .data import Example, build_messages  # noqa: E402
from .store import Answer, Store, cache_key  # noqa: E402

litellm.telemetry = False
litellm.suppress_debug_info = True

ATTEMPTS = 3
RETRY_ON = (litellm.RateLimitError, litellm.InternalServerError,
            litellm.ServiceUnavailableError, litellm.APIConnectionError)


def _api_key(model: Model) -> str | None:
    if model.api_key_env:
        key = os.environ.get(model.api_key_env)
        if not key:
            raise UserError(f"{model.name}: environment variable {model.api_key_env} is not set.")
        return key
    # Without this LiteLLM would send OPENAI_API_KEY to whatever server api_base names.
    return "not-needed" if model.api_base else None


def call_model(model: Model, messages: list[dict], timeout: float) -> Answer:
    key = _api_key(model)
    for attempt in range(1, ATTEMPTS + 1):
        start = time.perf_counter()
        try:
            response = litellm.completion(
                model=model.model, messages=messages, api_base=model.api_base, api_key=key,
                timeout=timeout, max_retries=0, num_retries=0, **model.params)
            break
        except Exception as e:  # LiteLLM surfaces many provider-specific errors
            if attempt < ATTEMPTS and isinstance(e, RETRY_ON) and not isinstance(e, litellm.Timeout):
                time.sleep(2 ** attempt)
                continue
            return Answer(error=f"{type(e).__name__}: {e}"[:500])
    latency = time.perf_counter() - start
    if not response.choices:
        return Answer(error="the provider returned no answer")
    choice, usage = response.choices[0], getattr(response, "usage", None)
    try:
        cost = litellm.completion_cost(completion_response=response, model=model.model)
    except Exception:  # raised for models missing from the price list
        cost = None
    return Answer(
        output=choice.message.content or "", latency=latency,
        tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
        tokens_out=getattr(usage, "completion_tokens", 0) or 0,
        cost=cost or None,  # LiteLLM reports 0 for some models it has no price for
        truncated=choice.finish_reason == "length")


def run(cfg: Config, examples: list[Example], store: Store, *, refresh: bool = False,
        cached_only: bool = False, partial: bool = False, on_answer: Callable[[Model, Example, Answer, bool], None]
        = lambda *_: None) -> dict[str, dict[str, Answer]]:
    """Return answers[model name][example id]. Models run one after another.

    cached_only calls no models. It needs every answer to be saved, unless partial is set.
    """
    prompts = {e.id: build_messages(cfg.prompt, e) for e in examples}
    if not cached_only:
        for model in cfg.models:
            _api_key(model)  # fail before spending anything
    answers: dict[str, dict[str, Answer]] = {}
    for model in cfg.models:
        done = answers[model.name] = {}
        todo = []
        for e in examples:
            key = cache_key(model, prompts[e.id])
            hit = None if refresh else store.get(key)
            if hit:
                done[e.id] = hit
                on_answer(model, e, hit, True)
            else:
                todo.append((e, key))
        if cached_only:
            if not todo or partial:
                continue
            raise UserError(f"{model.name} has no saved answer for {len(todo)} of "
                            f"{len(examples)} examples. Use 'jym run' first.")
        pool = ThreadPoolExecutor(cfg.concurrency)
        try:
            jobs = {pool.submit(call_model, model, prompts[e.id], cfg.timeout): (e, key)
                    for e, key in todo}
            for job in as_completed(jobs):
                e, key = jobs[job]
                done[e.id] = answer = job.result()
                if not answer.error:  # failures are retried on the next run
                    store.put(key, model, answer)
                on_answer(model, e, answer, False)
        finally:
            pool.shutdown(cancel_futures=True)
    return answers
