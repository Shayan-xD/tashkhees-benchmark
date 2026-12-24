"""OpenAI-compatible LLM access. Provider, model and base URL come from the model registry
(data/models.yaml, agent/models.py) or, for the default, from .env, so Groq, OpenAI, Anthropic
and Gemini all go through the same client.

Rate limits: a 429 is retried after Retry-After (header, retry-after-ms, or 'try again in ...'
in the message), else after a capped exponential backoff; the waits for one ticket share a
total time limit (LLM_MAX_WAIT_PER_TICKET, default 600 s). A daily / quota-exhausted error
raises DailyLimitReached at once: waiting would not help, callers stop cleanly (exit code 3).
"""
import logging
import os
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import openai
from dotenv import load_dotenv

from . import keys as keyring, models

log = logging.getLogger("agent.llm")

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

MAX_ATTEMPTS = 6
MAX_WAIT = 90.0  # seconds; cap on a single retry wait
DEFAULT_WAIT_BUDGET = 600.0  # seconds of rate-limit waiting allowed per ticket


def wait_budget() -> float:
    try:
        return float(os.getenv("LLM_MAX_WAIT_PER_TICKET") or DEFAULT_WAIT_BUDGET)
    except ValueError:
        return DEFAULT_WAIT_BUDGET


def _get(obj, name, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def normalize_usage(u) -> dict:
    """Provider usage -> {prompt, completion, total, cached_prompt}.
    prompt includes cached prompt tokens (OpenAI convention). Cached tokens come from
    prompt_tokens_details.cached_tokens (OpenAI, Groq, Gemini when reported) or Anthropic-style
    cache_read_input_tokens; a provider that reports none gives 0."""
    prompt, completion = _int(_get(u, "prompt_tokens")), _int(_get(u, "completion_tokens"))
    if not prompt and _get(u, "input_tokens") is not None:  # Anthropic-native names, defensive
        prompt = _int(_get(u, "input_tokens")) + _int(_get(u, "cache_read_input_tokens"))
        completion = completion or _int(_get(u, "output_tokens"))
    cached = _int(_get(_get(u, "prompt_tokens_details"), "cached_tokens")) or _int(_get(u, "cache_read_input_tokens"))
    total = _int(_get(u, "total_tokens")) or prompt + completion
    return {"prompt": prompt, "completion": completion, "total": total, "cached_prompt": min(cached, prompt)}


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cached_prompt_tokens: int = 0
    max_call_prompt_tokens: int = 0  # largest single request (Claude Haiku 5.5 prices by request size)
    rate_limit_waits: int = 0
    waited_secs: float = 0.0
    wait_budget: float | None = None  # None: LLM_MAX_WAIT_PER_TICKET
    # seconds of each LLM request, failed attempts included (rate-limit sleeps are not)
    call_secs: list[float] = field(default_factory=list)

    def add(self, u) -> None:
        self.calls += 1
        if u is not None:
            n = normalize_usage(u)
            self.prompt_tokens += n["prompt"]
            self.completion_tokens += n["completion"]
            self.total_tokens += n["total"]
            self.cached_prompt_tokens += n["cached_prompt"]
            self.max_call_prompt_tokens = max(self.max_call_prompt_tokens, n["prompt"])

    def record_call(self, secs: float) -> None:
        self.call_secs.append(round(secs, 2))
        log.debug("LLM request %d took %.2fs", len(self.call_secs), secs)

    def tokens(self) -> dict:
        """The stored token fields (same keys as before, plus cached_prompt and max_call_prompt)."""
        return {"prompt": self.prompt_tokens, "completion": self.completion_tokens, "total": self.total_tokens,
                "cached_prompt": self.cached_prompt_tokens, "max_call_prompt": self.max_call_prompt_tokens}


def model_name() -> str:
    return os.environ["GROQ_MODEL"]


def make_client(spec: "models.ModelSpec | None" = None, state: "keyring.KeyState | None" = None,
                http_client=None):
    """A client for the model's keys (GROQ_API_KEY, GROQ_API_KEY_2, ...): one OpenAI client per
    key, used in turn when a key's daily quota is used up (agent/keys.py). Same model only."""
    spec = spec or models.default_spec()
    found = keyring.load_keys(spec.api_key_env, override_env=spec.fallback_key_env)
    if spec.free:  # free tier: the first key only; extra keys must never raise a per-account free quota
        found = found[:1]
    if not found:
        raise MissingKeyError(spec.missing_key_message())

    def make(key):
        return openai.OpenAI(api_key=key.value, base_url=spec.base_url, http_client=http_client,
                             max_retries=0,  # retries are handled here, honouring retry-after
                             timeout=float(os.environ.get("LLM_TIMEOUT_SECONDS", "120") or 120))
    client = keyring.RotatingClient(spec.model, found, make, state,
                                    rotate_on_rate_limit=spec.provider == "openrouter")
    client.base_url = spec.base_url
    return client


# What the model call in this process is waiting for, if anything: read by the review app's live status.
WAITING: dict = {"until": 0.0, "reason": ""}


class MissingKeyError(RuntimeError):
    """The model's API key variable is not set in .env."""


class DailyLimitReached(RuntimeError):
    """A daily / account quota is used up (any provider). Waiting is pointless; stop the run."""


QuotaExhausted = DailyLimitReached

DAILY_WAIT_THRESHOLD = 300.0  # a retry-after longer than this is treated as a daily limit
# Lower-case markers of "used up for the day / out of credit", per provider.
QUOTA_MARKERS = {
    "groq": ("tokens per day", "(tpd)", "requests per day", "(rpd)"),
    "openai": ("insufficient_quota", "exceeded your current quota", "billing_hard_limit"),
    "gemini": ("perday", "per day", "per_day"),
    "anthropic": ("credit balance is too low", "reached your specified api usage limits", "spend limit"),
    "openrouter": ("free-models-per-day", "insufficient credits", "requires more credits", "key limit exceeded"),
    # Requesty free models: 200 requests/day per organization, then "a rate limit error until the window resets"
    # (docs.requesty.ai/features/free-models.md). The docs give no exact message; a 429 naming a daily limit, or
    # with a retry-after over DAILY_WAIT_THRESHOLD, stops the run.
    "requesty": ("daily limit", "daily request", "requests per day", "per day"),
}
_ALL_MARKERS = tuple(m for ms in QUOTA_MARKERS.values() for m in ms)
# Groq/OpenAI: "try again in 7m12.5s"; Gemini: "Please retry in 30.5s".
_TRY_AGAIN = re.compile(r"(?:try again|retry) in (?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?", re.I)


def _error_text(err: openai.APIError) -> str:
    """Provider error text with anything key-like removed (it may be stored or logged)."""
    return keyring.redact(f"{getattr(err, 'message', '')} {err.body if getattr(err, 'body', None) else ''} {err}")


def is_quota_exhausted(err: openai.APIError, wait: float | None = None) -> bool:
    """A 429 (or Anthropic's 400 'credit balance') that will not clear by waiting minutes."""
    status = getattr(err, "status_code", None)
    if status not in (400, 402, 403, 429):
        return False
    text = _error_text(err).lower()
    if any(m in text for m in _ALL_MARKERS):
        return True
    return status == 429 and (wait or 0) > DAILY_WAIT_THRESHOLD


def retry_after_secs(err: openai.APIStatusError) -> float | None:
    """Seconds to wait: retry-after-ms / retry-after headers, else 'try again in 7m12.5s'."""
    headers = getattr(getattr(err, "response", None), "headers", None) or {}
    try:
        return float(headers.get("retry-after-ms")) / 1000.0
    except (TypeError, ValueError):
        pass
    try:
        return float(headers.get("retry-after"))
    except (TypeError, ValueError):
        pass
    m = _TRY_AGAIN.search(_error_text(err))
    if m and any(m.groups()):
        h, mins, s = (float(g) if g else 0.0 for g in m.groups())
        return h * 3600 + mins * 60 + s
    return None


def chat(client, usage: Usage, **kwargs):
    """chat.completions.create with retry on 429 / transient server errors.
    Raises DailyLimitReached at once on a daily/quota error instead of waiting; re-raises the
    error when the ticket's total wait budget would be exceeded."""
    budget = usage.wait_budget if usage.wait_budget is not None else wait_budget()
    from .provider import BREAKER, CircuitOpen
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if not BREAKER.allow():  # D23: the provider failed repeatedly; fail fast, the poller retries later
            raise CircuitOpen(f"the model provider is failing; paused for {BREAKER.remaining():.0f}s")
        t0 = time.perf_counter()
        try:
            try:
                resp = client.chat.completions.create(**kwargs)
            finally:
                usage.record_call(time.perf_counter() - t0)
            usage.add(getattr(resp, "usage", None))
            BREAKER.success()
            return resp
        except (openai.BadRequestError, openai.PermissionDeniedError) as e:
            if is_quota_exhausted(e):
                raise DailyLimitReached(_error_text(e).strip()[:400]) from e
            raise
        except (openai.RateLimitError, openai.InternalServerError, openai.APIConnectionError) as e:
            wait = retry_after_secs(e) if isinstance(e, openai.APIStatusError) else None
            if isinstance(e, openai.RateLimitError):
                if is_quota_exhausted(e, wait):
                    raise DailyLimitReached(_error_text(e).strip()[:400]) from e
                usage.rate_limit_waits += 1
            if attempt == MAX_ATTEMPTS:
                if not isinstance(e, openai.RateLimitError):
                    BREAKER.failure()  # one exhausted call = one provider failure; a 429 is not a failure
                raise
            # Retry-After when given; else exponential backoff with jitter (D23)
            wait = min(max(wait if wait is not None else 2.0 ** attempt * random.uniform(0.8, 1.2), 0.5), MAX_WAIT)
            if usage.waited_secs + wait > budget:
                raise  # the ticket's time limit for rate-limit waits is used up: infra error, retried later
            usage.waited_secs += wait
            WAITING.update(until=time.time() + wait, reason="rate_limit" if isinstance(e, openai.RateLimitError)
                           else "retrying")  # shown on the ticket page in plain words (stage 4); no behaviour change
            time.sleep(wait)
