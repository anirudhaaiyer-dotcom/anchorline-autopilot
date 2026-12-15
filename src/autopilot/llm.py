import time
from dataclasses import dataclass

import httpx

from . import logs
from .config import Llm

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_STATUS = (429, 500, 502, 503, 504)


class LlmError(Exception):
    """Not worth retrying (bad request, bad key, malformed reply)."""


class Unreachable(LlmError):
    """Every attempt timed out or got a retryable status."""


@dataclass
class Result:
    text: str
    model: str
    tokens_in: int
    tokens_out: int


def _post(model: str, key: str, body: dict, timeout: float) -> httpx.Response:
    # fresh connection each time: a pooled one goes stale during a long model wait
    with httpx.Client(headers={"Connection": "close", "x-goog-api-key": key},
                      timeout=httpx.Timeout(timeout, connect=10.0)) as c:
        return c.post(URL.format(model=model), json=body)


def worst_case_s(cfg: Llm, with_fallback: bool = True) -> float:
    one = cfg.attempts * cfg.timeout_s + sum(cfg.waits[: cfg.attempts - 1])
    return one * (2 if with_fallback and cfg.fallback_model else 1)


def _attempt(model, key, body, cfg, post, sleep) -> Result:
    for n in range(cfg.attempts):
        try:
            r = post(model, key, body, cfg.timeout_s)
        except httpx.HTTPError:
            r = None
        if r is not None and r.status_code == 200:
            try:
                j = r.json()
                u = j.get("usageMetadata", {})
                return Result(j["candidates"][0]["content"]["parts"][0]["text"], model,
                              u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0))
            except (KeyError, IndexError, ValueError) as e:
                raise LlmError(f"malformed reply: {type(e).__name__}") from e
        if r is not None and r.status_code not in RETRY_STATUS:
            raise LlmError(f"HTTP {r.status_code}")
        if n < cfg.attempts - 1:
            sleep(cfg.waits[n])
    raise Unreachable(model)


def generate(system: str, user: str, model: str, cfg: Llm, key: str,
             post=_post, sleep=time.sleep) -> Result:
    """JSON-mode call. The fallback model is used only when the main one is unreachable,
    never because the output was invalid (that is the caller's concern)."""
    if not model or not key:
        raise LlmError("model or key not configured")
    if worst_case_s(cfg) > cfg.job_budget_s:
        raise LlmError("retry budget exceeds job window")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
    }
    for m in (model, cfg.fallback_model):
        if not m:
            continue
        try:
            return _attempt(m, key, body, cfg, post, sleep)
        except Unreachable:
            logs.log("llm_unreachable", model=m)
    raise Unreachable("all models unreachable")
