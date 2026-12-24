"""Several API keys for the SAME model, used in turn when one key's daily quota is used up.

Keys come only from .env: GROQ_API_KEY, GROQ_API_KEY_2, GROQ_API_KEY_3, ... (any number that
exist; the same pattern works for other providers' key variables). They are shown everywhere
only as labels: "key 1", "key 2", ... Never the key or any part of it.

On HTTP 429:
- per-minute limit / short Retry-After: NOT handled here. The error goes back to llm.chat,
  which waits and retries with the same key (unchanged behaviour).
- daily quota used up ("tokens per day", or a Retry-After longer than llm.DAILY_WAIT_THRESHOLD):
  the key is marked exhausted until its reset time and the same request is retried with the
  next key. Reset time: the wait the response gives ("try again in 7m12s" / retry-after),
  else the next 00:00 UTC (05:00 PKT, Groq's daily reset).
- every key exhausted: llm.DailyLimitReached, so runs stop cleanly (exit code 3) and resume
  later.

The exhausted state is kept in data/key_state.json (git-ignored): key variable NAME, label,
model and reset time; never a key. A restart does not retry a dead key; after its reset time
the key is used again automatically. If you replace a key's value in .env before its reset,
delete data/key_state.json.

This only spreads work over keys you legitimately own. It never creates accounts and never
works around per-request or per-minute limits (those are always waited out).
"""
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "data" / "key_state.json"
log = logging.getLogger("agent.keys")

_KEY_LIKE = re.compile(r"\b(gsk_|sk-ant-|sk-proj-|sk-|AIza)[A-Za-z0-9_\-]{6,}")
_ORG_ID = re.compile(r"\borg_[0-9a-z]{20,}")  # provider account ids in error messages (Groq): not secret, not kept


@dataclass(frozen=True)
class Key:
    label: str      # "key 1"
    env: str        # "GROQ_API_KEY_2" (the variable NAME)
    value: str      # never logged, printed or stored

    def __repr__(self):
        return f"Key({self.label!r}, {self.env!r})"


def key_vars(base: str, env=None) -> list[str]:
    """[BASE, BASE_2, BASE_3, ...] (also BASE1, BASE2, ... as in OPEN_ROUTER_KEY1): every variable of that pattern
    that is set, in order."""
    env = os.environ if env is None else env
    # Windows stores variable names upper-cased (Requestify_KEY1 -> REQUESTIFY_KEY1): match names case-insensitively
    pat = re.compile(rf"^{re.escape(base)}(?:_?(\d+))?$", re.I if os.name == "nt" else 0)
    found = []
    for name, value in env.items():
        m = pat.match(name)
        if m and value and value.strip():
            found.append((int(m.group(1) or 1), name))
    return [name for _, name in sorted(found)]


def load_keys(base: str, env=None, override_env: tuple[str, ...] = ()) -> list[Key]:
    """Keys for one key variable. An override variable (LLM_API_KEY for the default model)
    keeps the old single-key behaviour when set."""
    env = os.environ if env is None else env
    for name in override_env:
        if (env.get(name) or "").strip():
            return [Key("key 1", name, env[name].strip())]
    return [Key(f"key {i}", name, env[name].strip()) for i, name in enumerate(key_vars(base, env), 1)]


def redact(text: str, keys=()) -> str:
    """Remove any key value, anything that looks like a key, and provider organization ids from a message."""
    text = str(text)
    for k in keys:
        if k.value:
            text = text.replace(k.value, "[redacted]")
    return _ORG_ID.sub("org_[redacted]", _KEY_LIKE.sub("[redacted]", text))


def next_daily_reset(now: datetime) -> datetime:
    """Groq's daily reset: 00:00 UTC = 05:00 PKT."""
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


class KeyState:
    """Exhausted keys per model, persisted in data/key_state.json (no key values)."""

    def __init__(self, path: Path | None = None, now: Callable[[], datetime] | None = None):
        self.path = Path(path or STATE_FILE)
        self.now = now or (lambda: datetime.now(timezone.utc))
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self._data = data.get("exhausted", {}) if isinstance(data, dict) else {}
            self._requests = data.get("requests", {}) if isinstance(data, dict) else {}
        except (OSError, ValueError):
            self._data, self._requests = {}, {}

    def reload(self) -> None:
        """Re-read the file, so a key another holder of the file stopped (e.g. a harness's token line) counts at
        once. A missing or unreadable file keeps what is in memory (every mark is saved, so nothing is lost)."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and isinstance(data.get("exhausted", {}), dict):
            self._data = data.get("exhausted", {})
            self._requests = data.get("requests", {}) if isinstance(data.get("requests", {}), dict) else {}

    @staticmethod
    def _id(model: str, key: Key) -> str:
        return f"{model}|{key.env}"

    def until(self, model: str, key: Key) -> datetime | None:
        """Reset time if the key is still exhausted for this model, else None."""
        entry = self._data.get(self._id(model, key))
        if not entry:
            return None
        try:
            until = datetime.fromisoformat(entry["until"])
        except (KeyError, ValueError):
            return None
        if until <= self.now():
            self._data.pop(self._id(model, key), None)  # reset time reached: usable again
            self._save()
            return None
        return until

    def mark(self, model: str, key: Key, until: datetime, reason: str) -> None:
        self._data[self._id(model, key)] = {"model": model, "label": key.label, "env": key.env,
                                            "until": until.isoformat(timespec="seconds"), "reason": reason[:200]}
        self._save()

    def count(self, model: str, key: Key) -> int:
        """One more request sent with this key for this model (labels only, saved with the state)."""
        e = self._requests.setdefault(self._id(model, key), {"model": model, "label": key.label, "n": 0})
        e["n"] += 1
        self._save()
        return e["n"]

    def requests(self, model: str, key: Key) -> int:
        return int((self._requests.get(self._id(model, key)) or {}).get("n", 0))

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        body = {"exhausted": self._data, **({"requests": self._requests} if self._requests else {})}
        tmp.write_text(json.dumps(body, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)


class _Completions:
    def __init__(self, owner: "RotatingClient"):
        self.create = owner.create


class RotatingClient:
    """Looks like an OpenAI client (client.chat.completions.create) but holds one client per key
    of the same model and moves to the next key when one key's daily quota is used up."""

    def __init__(self, model: str, keys: list[Key], make: Callable[[Key], object],
                 state: KeyState | None = None, rotate_on_rate_limit: bool = False):
        from . import llm  # late import: llm imports this module
        self._llm = llm
        if not keys:
            raise llm.MissingKeyError("no API key set")
        self.model, self.keys, self._make = model, keys, make
        self.rotate_on_rate_limit = rotate_on_rate_limit  # OpenRouter: a per-minute limit moves to the next key
        self.state = state or KeyState()
        self._clients: dict[str, object] = {}
        self.events: list[str] = []      # human-readable, labels only (e.g. for result notes)
        self.used: list[str] = []        # label of every successful call, in order
        self.chat = type("Chat", (), {})()
        self.chat.completions = _Completions(self)
        self.current = self._first_usable()

    @property
    def label(self) -> str | None:
        """Label of the key that answered the last successful call."""
        return self.used[-1] if self.used else None

    def _usable(self) -> list[Key]:
        return [k for k in self.keys if self.state.until(self.model, k) is None]

    def _first_usable(self) -> Key:
        usable = self._usable()
        if not usable:
            raise self._llm.DailyLimitReached(self._all_exhausted_message())
        return usable[0]

    def _all_exhausted_message(self) -> str:
        times = [t for t in (self.state.until(self.model, k) for k in self.keys) if t]
        soonest = min(times).strftime("%Y-%m-%d %H:%M UTC") if times else "unknown"
        return (f"all {len(self.keys)} API key(s) have used up their daily quota for model {self.model}; "
                f"the first resets at {soonest} (Groq: 05:00 PKT). Resume then with the same command.")

    def _client(self, key: Key):
        if key.env not in self._clients:
            self._clients[key.env] = self._make(key)
        return self._clients[key.env]

    def reset_time(self, err) -> datetime:
        wait = self._llm.retry_after_secs(err)
        now = self.state.now()
        if wait and wait > 0:
            return now + timedelta(seconds=wait)
        return next_daily_reset(now)

    def _honour_state(self) -> None:
        """Before every call: re-read the key state and leave the current key if it was stopped since (a daily
        quota, or a harness's token line). A stopped key is never used again until its reset time."""
        self.state.reload()
        if self.state.until(self.model, self.current) is None:
            return
        stopped = self.current
        self.current = self._first_usable()  # DailyLimitReached when every key is stopped
        self.events.append(f"{stopped.label} is stopped in the key state; switched to {self.current.label}")
        log.warning("%s is stopped in the key state; switching to %s", stopped.label, self.current.label)

    def create(self, **kwargs):
        llm = self._llm
        tried: set[str] = set()
        while True:
            self._honour_state()
            key = self.current
            tried.add(key.env)
            if self.rotate_on_rate_limit:  # OpenRouter: per-key request counts (free models cap requests per day)
                self.state.count(self.model, key)
            try:
                resp = self._client(key).chat.completions.create(**kwargs)
            except llm.openai.APIStatusError as e:
                no_credit = getattr(e, "status_code", None) == 402  # OpenRouter: out of credit on this account
                if not isinstance(e, llm.openai.RateLimitError) and not no_credit:
                    raise
                wait = llm.retry_after_secs(e)
                if not no_credit and not llm.is_quota_exhausted(e, wait):
                    others = [k for k in self._usable() if k.env not in tried]
                    if self.rotate_on_rate_limit and others:
                        self.current = others[0]
                        self.events.append(f"{key.label} hit a rate limit; switched to {self.current.label}")
                        log.warning("%s hit a rate limit; switching to %s", key.label, self.current.label)
                        continue
                    raise  # per-minute limit: llm.chat waits and retries on the same key
                until = next_daily_reset(self.state.now()) if no_credit else self.reset_time(e)
                self.state.mark(self.model, key, until, redact(llm._error_text(e), self.keys))
                usable = self._usable()
                nxt = [k for k in usable if k.env not in tried] or usable  # untried keys first
                msg = (f"{key.label} used up its daily quota for {self.model} (resets "
                       f"{until.strftime('%Y-%m-%d %H:%M UTC')})")
                if not nxt:
                    self.events.append(msg + "; no other key left")
                    log.warning("%s; no other key left", msg)
                    raise llm.DailyLimitReached(self._all_exhausted_message()) from None
                self.current = nxt[0]
                self.events.append(f"{msg}; switched to {self.current.label}")
                log.warning("%s; switching to %s", msg, self.current.label)
                continue
            self.used.append(key.label)
            return resp
