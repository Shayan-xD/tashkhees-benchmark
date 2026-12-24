"""Model registry (data/models.yaml): short name -> provider, model id, base URL, the NAME of the
.env variable holding the API key, and request settings. Keys are read from the environment
only when a client is made; they are never stored, printed or logged here.

    python -m agent.models                         # list the registry and which keys are set
    python -m agent.models groq-models             # model ids your Groq key can use (GET, no tokens)
    python -m agent.models add-groq <model_id> [--name NAME] [--tool-calling yes|no|unverified]

The default model is unchanged: GROQ_MODEL / LLM_BASE_URL / LLM_API_KEY or GROQ_API_KEY.
"""
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REGISTRY_FILE = ROOT / "data" / "models.yaml"
DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MAX_OUTPUT_TOKENS = 2048
PROVIDERS = ("groq", "openai", "anthropic", "gemini", "openrouter", "requesty", "ollama")


class UnknownModelError(ValueError):
    pass


@dataclass(frozen=True)
class ModelSpec:
    name: str
    provider: str
    model: str
    base_url: str
    api_key_env: str
    temperature: float | None = 0
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    max_tokens_param: str = "max_tokens"
    verified: str = ""
    tool_calling: str = "unverified"   # yes | no | unverified (from the provider's docs)
    fallback_key_env: tuple[str, ...] = field(default=())  # tried first (LLM_API_KEY for the default)
    free: bool = False  # a free-tier model: never charged, and ONE key only (a free quota is per account)

    def api_key(self) -> str | None:
        for env in (*self.fallback_key_env, self.api_key_env):
            if os.getenv(env):
                return os.environ[env]
        return None

    def has_key(self) -> bool:
        return self.api_key() is not None

    def missing_key_message(self) -> str:
        return f"skipped {self.name}: {self.api_key_env} is not set in .env"

    def request_params(self) -> dict:
        """Settings sent with every chat call (temperature left out when null)."""
        p = {self.max_tokens_param: self.max_output_tokens}
        if self.temperature is not None:
            p["temperature"] = self.temperature
        return p


def _spec(entry: dict) -> ModelSpec:
    s = entry.get("settings") or {}
    missing = [k for k in ("name", "provider", "model", "base_url", "api_key_env") if not entry.get(k)]
    if missing:
        raise ValueError(f"data/models.yaml entry {entry.get('name', '?')!r} is missing {missing}")
    if entry["provider"] not in PROVIDERS:
        raise ValueError(f"data/models.yaml entry {entry['name']!r}: unknown provider {entry['provider']!r}")
    if s.get("max_tokens_param", "max_tokens") not in ("max_tokens", "max_completion_tokens"):
        raise ValueError(f"data/models.yaml entry {entry['name']!r}: bad max_tokens_param")
    return ModelSpec(name=str(entry["name"]), provider=entry["provider"], model=str(entry["model"]),
                     base_url=entry["base_url"], api_key_env=entry["api_key_env"],
                     temperature=s.get("temperature"),
                     max_output_tokens=int(s.get("max_output_tokens") or DEFAULT_MAX_OUTPUT_TOKENS),
                     max_tokens_param=s.get("max_tokens_param", "max_tokens"),
                     verified=str(entry.get("verified") or ""),
                     tool_calling=_tool_calling(entry.get("tool_calling", "unverified")),
                     free=entry.get("free") is True)


def _tool_calling(v) -> str:
    v = {True: "yes", False: "no"}.get(v, v)
    if v not in ("yes", "no", "unverified"):
        raise ValueError(f"data/models.yaml: tool_calling must be yes, no or unverified (got {v!r})")
    return v


def load_registry(path: Path | str | None = None) -> dict[str, ModelSpec]:
    data = yaml.safe_load(Path(path or REGISTRY_FILE).read_text(encoding="utf-8")) or {}
    specs = [_spec(e) for e in data.get("models") or []]
    names = [s.name for s in specs]
    if len(names) != len(set(names)):
        raise ValueError("data/models.yaml has duplicate model names")
    return {s.name: s for s in specs}


def default_spec(model: str | None = None) -> ModelSpec:
    """The current default, exactly as before the registry: everything from .env."""
    m = model or os.getenv("GROQ_MODEL")
    if not m:  # no model id is hard-coded: the default comes from .env only
        raise UnknownModelError("GROQ_MODEL is not set in .env (the default model)")
    return ModelSpec(name=m, provider="groq", model=m, base_url=os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL),
                     api_key_env="GROQ_API_KEY", temperature=0, max_output_tokens=DEFAULT_MAX_OUTPUT_TOKENS,
                     fallback_key_env=("LLM_API_KEY",))


def resolve(name: str | None = None, registry: dict[str, ModelSpec] | None = None,
            strict: bool = False) -> ModelSpec:
    """Short name or model id -> ModelSpec.
    None or the GROQ_MODEL id -> the .env default (unchanged behaviour). A registry name or a
    registry model id -> that entry. Any other id -> the .env endpoint with that model id
    (as eval/run_eval.py --models openai/gpt-oss-20b always worked), or, with strict=True
    (eval.compare), an UnknownModelError so a typo does not silently hit the default endpoint."""
    if not name or name == os.getenv("GROQ_MODEL"):
        return default_spec(name)
    reg = load_registry() if registry is None else registry
    if name in reg:
        return reg[name]
    by_id = [s for s in reg.values() if s.model == name]
    if len(by_id) == 1:
        return by_id[0]
    if not strict:
        return default_spec(name)
    raise UnknownModelError(f"unknown model {name!r}; known: {', '.join(reg) or '(none)'} "
                            "(see data/models.yaml, python -m agent.models)")


def split_names(values) -> list[str]:
    """--models a,b c  ->  [a, b, c] (commas or spaces)."""
    out = []
    for v in values or []:
        out += [x.strip() for x in str(v).split(",") if x.strip()]
    return list(dict.fromkeys(out))


def available(names, registry=None, report=print, strict: bool = False) -> list[ModelSpec]:
    """Resolve names; entries whose key is not set are skipped with a message (never an error)."""
    out = []
    for n in names:
        spec = resolve(n, registry, strict)
        if spec.tool_calling == "no":
            report(f"skipped {spec.name}: it does not support tool calling (data/models.yaml), the agent needs tools")
        elif spec.has_key():
            if spec.tool_calling == "unverified":
                report(f"note: tool calling for {spec.name} is unverified (check the provider's docs)")
            out.append(spec)
        else:
            report(spec.missing_key_message())
    return out


# ------------------------------------------------------------------ Groq helpers

GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"


def groq_models(transport=None, env=None) -> list[dict]:
    """GET /models with the first Groq key: the ids this account can use. Costs no tokens.
    The key is only put in the Authorization header; errors never contain it."""
    import json
    import urllib.error
    import urllib.request

    from .keys import load_keys, redact
    keys = load_keys("GROQ_API_KEY", env=env)
    if not keys:
        raise RuntimeError("GROQ_API_KEY is not set in .env")
    headers = {"Authorization": f"Bearer {keys[0].value}", "User-Agent": "erp-diag/1"}

    def urllib_get(url, hdrs):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=30) as r:
                return r.status, r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", errors="replace")
    status, text = (transport or urllib_get)(GROQ_MODELS_URL, headers)
    if status >= 400:
        raise RuntimeError(f"Groq GET /models failed: HTTP {status}: {redact(text, keys)[:200]}")
    return sorted(json.loads(text).get("data", []), key=lambda m: m.get("id", ""))


def add_groq(model_id: str, name: str | None = None, tool_calling: str = "unverified",
             available: list[dict] | None = None, path: Path | None = None, today: str | None = None) -> str:
    """Append a Groq entry to data/models.yaml (text append: comments are kept). Refuses an id
    the account cannot use (not listed by GET /models) or one already in the registry."""
    from datetime import date
    path = Path(path or REGISTRY_FILE)
    tool_calling = _tool_calling(tool_calling)
    ids = {m.get("id") for m in (available if available is not None else groq_models())}
    if model_id not in ids:
        raise ValueError(f"{model_id!r} is not listed by Groq's GET /models for your key; available: "
                         f"{', '.join(sorted(i for i in ids if i))}")
    reg = load_registry(path)
    name = name or model_id.split("/")[-1]
    if name in reg or any(s.model == model_id for s in reg.values()):
        raise ValueError(f"{model_id!r} / {name!r} is already in {path.name}")
    when = today or date.today().isoformat()
    lines = [
        "",
        f"  - name: {name}",
        "    provider: groq",
        f"    model: {model_id}",
        "    base_url: https://api.groq.com/openai/v1",
        "    api_key_env: GROQ_API_KEY",
        "    settings: {temperature: 0, max_output_tokens: 2048}",
        f"    tool_calling: {tool_calling}",
        f'    verified: "{when} add-groq: listed by Groq GET /models for this key. Tool calling: {tool_calling} '
        '(check https://console.groq.com/docs/tool-use). Price and limits: unverified."',
    ]
    text = path.read_text(encoding="utf-8")
    path.write_text(text.rstrip("\n") + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    load_registry(path)  # still valid
    return name


def main(argv=None) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="python -m agent.models")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("groq-models", help="ids your Groq key can use (GET /models, no tokens)")
    add = sub.add_parser("add-groq", help="append a Groq model to data/models.yaml")
    add.add_argument("model_id")
    add.add_argument("--name")
    add.add_argument("--tool-calling", default="unverified", choices=["yes", "no", "unverified"])
    a = p.parse_args(argv)
    if a.cmd == "groq-models":
        reg_ids = {s.model for s in load_registry().values()}
        for m in groq_models():
            print(f"{m.get('id', ''):45} owner={m.get('owned_by', '')!s:16} context={m.get('context_window')} "
                  f"{'(in registry)' if m.get('id') in reg_ids else ''}")
        return 0
    if a.cmd == "add-groq":
        try:
            name = add_groq(a.model_id, a.name, a.tool_calling)
        except (ValueError, RuntimeError) as e:
            print(f"error: {e}")
            return 2
        print(f"added {name} ({a.model_id}) to data/models.yaml; tool calling: {a.tool_calling}. "
              "Add its price to data/pricing.yaml only from Groq's pricing page.")
        return 0
    reg = load_registry()
    d = default_spec()
    print(f"default (from .env): {d.model} at {d.base_url} - key {'set' if d.has_key() else 'NOT set'}")
    from .keys import load_keys
    print(f"{'name':24} {'provider':10} {'model':26} {'key variable':18} {'tools':10} keys")
    for s in reg.values():
        n = len(load_keys(s.api_key_env))
        print(f"{s.name:24} {s.provider:10} {s.model:26} {s.api_key_env:18} {s.tool_calling:10} "
              f"{str(n) + ' set' if n else 'not set'}")
    return 0


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    sys.exit(main())
