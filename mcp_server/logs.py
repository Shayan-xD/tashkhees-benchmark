"""read_log: a short, filtered window of the Odoo server log.

The file is opened in binary READ mode only, and only its last SCAN_BYTES are
read, so the whole file is never loaded or returned. Path comes from config,
never from the caller.

Entries caused by the diagnostic account itself are hidden (see _is_own): its own
refused calls make Odoo log lines such as "User #8 deleted mail.message records"
(written by mail.thread cleanup before the access check refuses and rolls back) or
"Access Denied by ACLs ... uid: 8". They say nothing about the reported problem and
could mislead the model. The result reports how many were hidden.
"""
import os
import re
from datetime import datetime

from .config import ROOT

SCAN_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = 30
MAX_ENTRY_CHARS = 600
MAX_TOTAL_CHARS = 6000
LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
_ENTRY_START = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ \d+ (\w+) ")


def log_path() -> str:
    return os.getenv("ODOO_LOG_FILE") or str(ROOT / "odoo" / "logs" / "odoo.log")


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            pass
    raise ValueError(f"bad time '{value}', use 'YYYY-MM-DD HH:MM[:SS]' (UTC)")


def _tail_text(path: str) -> tuple[str, bool]:
    with open(path, "rb") as f:  # read-only
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - SCAN_BYTES))
        data = f.read(SCAN_BYTES)
    text = data.decode("utf-8", errors="replace")
    if size > SCAN_BYTES:
        text = text.split("\n", 1)[-1]  # drop the partial first line
    return text, size > SCAN_BYTES


def _entries(text: str):
    """Group lines into entries: a timestamped line plus its traceback lines."""
    current = None
    for line in text.splitlines():
        m = _ENTRY_START.match(line)
        if m:
            if current:
                yield current
            current = {"ts": datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"),
                       "level": m.group(2), "lines": [line]}
        elif current:
            current["lines"].append(line)
    if current:
        yield current


def _is_own(entry: dict, own_uid: int | None, own_login: str | None) -> bool:
    head = entry["lines"][0]
    if own_uid is not None and (f"User #{own_uid} " in head or f"uid: {own_uid}," in head
                                or f"uid {own_uid} " in head):
        return True
    return bool(own_login) and f"login:{own_login} " in head + " "


def _drop_own(entries: list[dict], own_uid: int | None, own_login: str | None) -> tuple[list[dict], int]:
    """Remove the diagnostic account's own entries, plus the odoo.http warning Odoo writes
    right after one of its refused calls (same second, no uid on that line)."""
    kept, hidden, prev_own = [], 0, None
    for e in entries:
        own = _is_own(e, own_uid, own_login)
        echo = (prev_own is not None and e["level"] == "WARNING" and " odoo.http: " in e["lines"][0]
                and e["ts"] == prev_own["ts"])
        if own or echo:
            hidden += 1
            prev_own = e if own else None
            continue
        prev_own = None
        kept.append(e)
    return kept, hidden


def _shorten(lines: list[str]) -> str:
    # Keep the head line and the end of any traceback (where the real error is).
    text = lines[0] if len(lines) <= 1 else "\n".join([lines[0], *(["..."] if len(lines) > 4 else []), *lines[-3:]])
    return text if len(text) <= MAX_ENTRY_CHARS else text[: MAX_ENTRY_CHARS - 3] + "..."


def read_log(keyword: str | None = None, level: str | None = None, since: str | None = None,
             until: str | None = None, tail: int = 20, *, path: str | None = None,
             own_uid: int | None = None, own_login: str | None = None) -> dict:
    try:
        t_from, t_to = _parse_time(since), _parse_time(until)
    except ValueError as e:
        return {"error": str(e)}
    if t_to and until and len(until.strip()) == 10:  # a bare date means "through that day"
        t_to = t_to.replace(hour=23, minute=59, second=59)
    min_level = LEVELS.index(level.upper()) if level and level.upper() in LEVELS else 0
    try:
        text, partial = _tail_text(path or log_path())
    except OSError as e:
        return {"error": f"cannot read log: {e.strerror or e}"}

    kw = keyword.lower() if keyword else None
    entries, hidden = _drop_own(list(_entries(text)), own_uid, own_login)
    matches = [e for e in entries
               if (e["level"] not in LEVELS or LEVELS.index(e["level"]) >= min_level)
               and (not t_from or e["ts"] >= t_from) and (not t_to or e["ts"] <= t_to)
               and (not kw or kw in "\n".join(e["lines"]).lower())]
    tail = max(1, min(int(tail), MAX_ENTRIES))
    out, total = [], 0
    for e in reversed(matches[-tail:]):  # newest first while budgeting, then restore order
        s = _shorten(e["lines"])
        if total + len(s) > MAX_TOTAL_CHARS:
            break
        out.append(s)
        total += len(s)
    out.reverse()
    return {"matched": len(matches), "returned": len(out), "truncated": len(out) < len(matches),
            "scanned_partial_file": partial, "hidden_own_entries": hidden, "entries": out}
