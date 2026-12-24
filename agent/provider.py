"""LLM provider adapter (D23). One interface: an object with chat.completions.create(**kwargs), the OpenAI shape.

- OpenAI-compatible (default: Groq): agent.llm.make_client(spec). Base URL, model and the list of keys are
  configuration (data/models.yaml, LLM_BASE_URL, GROQ_MODEL, GROQ_API_KEY, GROQ_API_KEY_2, ...), so any
  OpenAI-compatible endpoint (another host, a gateway in front of Bedrock, a local server) works without code
  changes. Keys rotate when one's quota is used up (agent/keys.py); 429 honours Retry-After; other failures back
  off exponentially with jitter; every request has a timeout (LLM_TIMEOUT_SECONDS, default 120).
- CircuitBreaker: after LLM_BREAKER_FAILURES consecutive provider failures (connection, 5xx, timeout) calls fail
  fast for LLM_BREAKER_SECONDS, then one trial call decides. A failing provider costs seconds, not minutes per
  ticket, and the poller's retry picks the work up later.
- FakeProvider: scripted replies for tests; no network.
No provider SDK other than `openai` is used.
"""
from __future__ import annotations

import os
import threading
import time
from types import SimpleNamespace
from typing import Protocol

import openai


class ChatClient(Protocol):
    chat: object  # .completions.create(**kwargs) -> response with .choices and .usage


class CircuitOpen(openai.OpenAIError):
    """The provider failed repeatedly; calls are paused (an infrastructure error, retried later)."""


class CircuitBreaker:
    def __init__(self, failures: int | None = None, cooldown: float | None = None):
        self.threshold = failures or int(os.environ.get("LLM_BREAKER_FAILURES", "5"))
        self.cooldown = cooldown or float(os.environ.get("LLM_BREAKER_SECONDS", "60"))
        self._fails = 0
        self._open_until = 0.0
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            return time.monotonic() >= self._open_until  # after the cooldown: half-open, one trial decides

    def remaining(self) -> float:
        return max(0.0, self._open_until - time.monotonic())

    def success(self) -> None:
        with self._lock:
            self._fails, self._open_until = 0, 0.0

    def failure(self) -> None:
        with self._lock:
            self._fails += 1
            if self._fails >= self.threshold:
                self._open_until = time.monotonic() + self.cooldown

    @property
    def state(self) -> str:
        return "open" if not self.allow() else ("half-open" if self._fails >= self.threshold else "closed")


BREAKER = CircuitBreaker()


class FakeProvider:
    """Replies from a script: each item is a text reply or an Exception to raise."""

    def __init__(self, script: list):
        self.script = list(script)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.script.pop(0) if self.script else "{}"
        if isinstance(item, BaseException):
            raise item
        msg = SimpleNamespace(content=item, tool_calls=None, role="assistant")
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="stop")],
                               usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15))
