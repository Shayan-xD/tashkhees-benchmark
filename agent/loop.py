"""Agent loop: ticket -> LLM with read-only tools -> validated verdict.

    python -m agent.loop "Ticket title" "Ticket body" --reporter demo
"""
import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from types import SimpleNamespace as NS
from datetime import datetime, timezone

import anyio
import openai

from . import keys, llm, models
from . import resolve
from .prompts import (BUDGET_PROMPT, CONCLUDE_PROMPT, PROPOSALS_PROMPT, REPEAT_MESSAGE, actions_block, actions_enabled,
                      evidence_retry_message, FOLLOWUP_PROMPT, NO_LOG_NOTE, REPAIR_PROMPT,
                      SYSTEM_PROMPT, followup_message, max_tool_calls, no_log_limitation, site_notes_block,
                      ticket_message)
from .toolbox import TRANSPORT_FAILURE
from .schema import ToolCall, check_evidence, finalize, normalize_verdict, parse_answer



_max_tool_calls = max_tool_calls  # AGENT_MAX_TOOL_CALLS; lives in prompts.py, whose prompt states it
MAX_TOOL_CALLS = _max_tool_calls()
EXTRA_TURNS = 4  # turns beyond the tool calls: final answer, malformed-call retry, repairs
MAX_TURNS = MAX_TOOL_CALLS + EXTRA_TURNS  # 19 with the default (was 12 calls + 4 = 16)
MAX_BAD_REQUESTS = 2
MAX_REPAIRS = 1
REPEATS_BEFORE_CONCLUDE = 2  # identical repeated tool calls before the model is told to answer (D21)
# 400 codes that mean "the model's output was malformed" (Groq). Any other 400 is the provider
# rejecting the request itself (e.g. a setting it does not accept): an infrastructure error.
MODEL_OUTPUT_ERRORS = {"tool_use_failed", "json_validate_failed"}
MAX_COMPLETION_TOKENS = models.DEFAULT_MAX_OUTPUT_TOKENS  # default model; others: data/models.yaml


@dataclass
class Ticket:
    title: str
    body: str
    reporter: str | None = None
    screenshot: str | None = None       # OCR text of the customer's images: a hint, never evidence
    screenshot_note: str | None = None  # e.g. "image 1 skipped: not a PNG, JPEG or WEBP image"
    site_notes: tuple[str, ...] = ()    # D26: reviewers' notes on this client's setup: unverified, never evidence
    # D28: round 2+ and re-runs: labelled data blocks (new customer content, earlier answers, hints); never evidence
    round_context: str | None = None


@dataclass
class FollowUp:
    """A follow-up run: the customer wrote again on a ticket the agent already answered."""
    previous_answer: str                 # what the customer was told (first diagnosis or last reply)
    new_comment: str                     # the customer's new comment(s), text only
    screenshot: str | None = None        # OCR text of images in the new comment
    screenshot_note: str | None = None


def _tool_call_dict(c) -> dict:
    d = {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
    # Provider extras on a tool call are sent back unchanged (Gemini 3 returns a thought signature
    # here and expects it in the next request; other providers send none).
    extra = getattr(c, "extra_content", None)
    if extra is None and isinstance(getattr(c, "model_extra", None), dict):
        extra = c.model_extra.get("extra_content")
    if extra:
        d["extra_content"] = extra.model_dump() if hasattr(extra, "model_dump") else extra
    return d


def _assistant_msg(msg) -> dict:
    return {"role": "assistant", "content": msg.content or "", "tool_calls": [_tool_call_dict(c) for c in msg.tool_calls]}


async def diagnose(ticket: Ticket, toolbox, client=None, model: str | None = None,
                   max_tool_calls: int = MAX_TOOL_CALLS, today: str | None = None,
                   followup: FollowUp | None = None, assistant: tuple[str, str] | None = None) -> dict:
    """assistant: (system prompt, user message) for the admin assistant (agent/assistant.py): same
    read-only tools, tool limit, evidence check and finalize; the answer adds "reply" and "revise"."""
    spec = model if isinstance(model, models.ModelSpec) else models.resolve(model)
    client = client or llm.make_client(spec)
    model = spec.model
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d (%A)")
    erp = getattr(toolbox, "erp", None)  # the client ERP the toolbox is connected to
    logs_ok = erp is None or erp.logs_available
    context = None if logs_ok else NO_LOG_NOTE.format(hosting=erp.hosting)
    notes_given = tuple(ticket.site_notes or ()) if assistant is None and followup is None else ()
    if notes_given and os.getenv("EVAL_RUN"):  # D26 held-out guard: evaluation runs never see site notes
        raise RuntimeError("site notes are not allowed in an evaluation run")
    if notes_given:
        context = "\n".join(x for x in (context, site_notes_block(notes_given)) if x)
    if ticket.round_context and assistant is None and followup is None:  # D28: labelled data, never evidence
        context = "\n".join(x for x in (context, ticket.round_context) if x)
    if assistant is not None:
        system, user = assistant
    elif followup is None:
        system = SYSTEM_PROMPT
        user = ticket_message(ticket.title, ticket.body, ticket.reporter, today, context,
                              ticket.screenshot, ticket.screenshot_note)
        if actions_enabled():  # the fix catalogue as data; off by default (evaluation unchanged)
            user += actions_block()
    else:  # same tools and limits; the prompt adds the follow-up rules and the "reply" field
        system = SYSTEM_PROMPT + FOLLOWUP_PROMPT
        user = followup_message(ticket.title, ticket.body, ticket.reporter, today, followup.previous_answer,
                                followup.new_comment, context, followup.screenshot, followup.screenshot_note)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    tools = toolbox.openai_tools()
    tool_names = {t["function"]["name"] for t in tools}
    trace: list[ToolCall] = []
    usage, notes, raw = llm.Usage(), [], None
    infra: list[str] = []  # infrastructure failures (LLM API, MCP transport): not model verdicts
    bad_requests = repairs = evidence_repairs = 0
    t0 = time.time()

    seen_calls: dict[str, ToolCall] = {}  # (tool, normalised args) -> first call that produced a result
    state = {"repeats": 0, "conclude": False, "asked_proposals": False}

    async def run_tool_calls(calls) -> None:
        messages.append(_assistant_msg(NS(content="", tool_calls=calls)))
        for c in calls:
            ref = f"T{len(trace) + 1}"
            if len(trace) >= max_tool_calls:
                messages.append({"role": "tool", "tool_call_id": c.id, "content": BUDGET_PROMPT})
                continue
            t1 = time.time()
            key = None
            try:
                args = json.loads(c.function.arguments or "{}")
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
            except ValueError as e:
                args, text, ok = {"_raw": (c.function.arguments or "")[:200]}, f"bad arguments: {e}", False
            else:
                key = c.function.name + "\x00" + json.dumps(args, sort_keys=True, ensure_ascii=False)
                first = seen_calls.get(key)
                if first is not None:
                    # Identical repeat: answer from the earlier result and say so in one short line.
                    trace.append(ToolCall(ref, c.function.name, args, first.ok, first.result, 0.0,
                                          repeat_of=first.ref))
                    notes.append(f"{ref} repeated {first.ref} (same tool and arguments); Odoo not called again")
                    messages.append({"role": "tool", "tool_call_id": c.id,
                                     "content": REPEAT_MESSAGE.format(ref=ref, first=first.ref)})
                    state["repeats"] += 1
                    if state["repeats"] >= REPEATS_BEFORE_CONCLUDE and not state["conclude"]:
                        state["conclude"] = True  # repeat guard (D21): the next turn must be the answer
                        notes.append(f"repeat guard: {state['repeats']} repeated calls; asked the model to conclude")
                    continue
                text, ok = await toolbox.call(c.function.name, args)
                if not ok and text.startswith(TRANSPORT_FAILURE):
                    infra.append(text[:200])
                    key = None  # a transport failure is retried, never cached
            call = ToolCall(ref, c.function.name, args, ok, text, round(time.time() - t1, 2))
            trace.append(call)
            if key is not None:
                seen_calls.setdefault(key, call)
            messages.append({"role": "tool", "tool_call_id": c.id,
                             "content": f"[{ref}] " + (text if ok else f"ERROR: {text}")})

    def needs_evidence_fix(answer: dict) -> bool:
        """Give the model one chance to re-quote evidence that failed verification."""
        nonlocal evidence_repairs
        if evidence_repairs >= MAX_REPAIRS or normalize_verdict(answer.get("verdict")) == "not sure":
            return False
        _, rejected = check_evidence(answer.get("evidence"), trace)
        if not rejected:
            return False
        evidence_repairs += 1
        problems = "; ".join(f"{r.get('ref', '?')}: {r['reason']}" for r in rejected)
        messages.extend([{"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)},
                         {"role": "user", "content": evidence_retry_message(rejected)}])
        notes.append(f"evidence failed verification ({problems}); asked model to correct it")
        return True

    def needs_proposals(answer: dict) -> bool:
        """A salvaged "cause" answer without a proposal list (the list is what a broken tool call loses): ask
        once for the same answer with its proposals (D21). Only when the fix catalogue was given."""
        if state["asked_proposals"] or not actions_enabled() or followup is not None or assistant is not None:
            return False
        if normalize_verdict(answer.get("verdict")) != "cause" or "proposed_actions" in answer:
            return False
        state["asked_proposals"] = True
        messages.extend([{"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)},
                         {"role": "user", "content": PROPOSALS_PROMPT}])
        notes.append("salvaged answer had no proposal list; asked once for it")
        return True

    force_text = False
    max_turns = max_tool_calls + EXTRA_TURNS
    for _ in range(max_turns):
        if state["conclude"] == True:  # noqa: E712 - once: the message, then tools stay off
            state["conclude"] = "sent"
            messages.append({"role": "user", "content": CONCLUDE_PROMPT})
        tool_choice = "none" if force_text or state["conclude"] or len(trace) >= max_tool_calls else "auto"
        try:
            resp = await anyio.to_thread.run_sync(lambda: llm.chat(
                client, usage, model=model, messages=messages, tools=tools, tool_choice=tool_choice,
                **spec.request_params()))
        except openai.BadRequestError as e:  # e.g. Groq "tool_use_failed"
            gen = _failed_generation(e)
            if not gen and _err_code(e) not in MODEL_OUTPUT_ERRORS:
                msg = f"LLM request rejected (400 {_err_code(e)}): {keys.redact(str(e))[:200]}"
                notes.append(msg)
                infra.append(msg)
                break
            bad_requests += 1
            answer = parse_answer(gen)
            if answer is not None:  # final answer sent as a call to a non-existent tool
                notes.append(f"final answer salvaged from rejected tool call ({_err_code(e)})")
                recovered_props = resolve.recover_proposals(answer, gen)
                if recovered_props:  # D21: proposals elsewhere in the rejected text are kept
                    answer["proposed_actions"] = recovered_props
                    notes.append(f"{len(recovered_props)} proposal(s) recovered from the rejected tool call")
                if needs_evidence_fix(answer):
                    continue
                if needs_proposals(answer):
                    continue
                raw = answer
                break
            recovered = _recover_tool_call(gen, tool_names, bad_requests)
            if recovered is not None:  # a valid tool call the provider failed to parse
                notes.append(f"recovered tool call {recovered.function.name} from {_err_code(e)}")
                await run_tool_calls([recovered])
                continue
            notes.append(f"LLM 400 ({_err_code(e)}), attempt {bad_requests}: {gen[:200]!r}")
            if bad_requests > MAX_BAD_REQUESTS:
                break
            force_text = True  # next turn: plain-text answer only
            messages.append({"role": "user", "content": "Your last tool call was malformed. "
                             "Do not call a tool now; reply with the final JSON answer as plain text."})
            continue
        except openai.OpenAIError as e:  # rate limit / server errors after retries
            msg = f"LLM call failed: {type(e).__name__}: {keys.redact(str(e))[:200]}"
            notes.append(msg)
            infra.append(msg)
            break
        force_text = False

        msg = resp.choices[0].message
        if msg.tool_calls:
            await run_tool_calls(msg.tool_calls)
            continue

        answer = parse_answer(msg.content)
        if answer is not None:
            if needs_evidence_fix(answer):
                continue
            if state["asked_proposals"] is True and "proposed_actions" not in answer:
                answer["proposed_actions"] = []
            raw = answer
            break
        if repairs >= MAX_REPAIRS:
            notes.append("final reply was not valid JSON")
            break
        repairs += 1
        messages += [{"role": "assistant", "content": msg.content or ""},
                     {"role": "user", "content": REPAIR_PROMPT}]
    else:
        notes.append(f"no final answer after {max_turns} turns")

    # Which key answered (labels only, e.g. "key 2"); key switches go into the notes.
    notes.extend(getattr(client, "events", []) or [])
    extra_refs: set[str] = set()
    if assistant is None and followup is None and raw is not None:
        try:  # D21: names -> ids, mapped records, notes read for deliberate states (read-only lookups)
            extra_refs = await resolve.prepare(raw, trace, toolbox, notes)
        except Exception as e:  # noqa: BLE001 - a failed lookup never loses the diagnosis
            notes.append(f"proposal lookups failed ({type(e).__name__}); proposals checked as given")
    out = finalize(raw, trace, notes, extra_refs)
    if followup is not None or assistant is not None:  # verdict and evidence are checked as usual
        reply = (raw or {}).get("reply") if isinstance(raw, dict) else None
        out["reply"] = " ".join(str(reply).split())[:1500] if reply else None
    if assistant is not None:
        out["revise"] = bool(isinstance(raw, dict) and raw.get("revise") is True)
        out["recheck"] = raw.get("recheck") if isinstance(raw, dict) else None  # validated in agent/assistant.py
    if notes_given:  # D26: stored with the diagnosis so a reviewer sees what the agent was told
        out["site_notes"] = list(notes_given)
    out.update({
        "client": erp.id if erp else None,
        "log_evidence": "available" if logs_ok else "unavailable",
        # Stated by code, not left to the model: without log access there is no log evidence.
        "limitations": [] if logs_ok else [no_log_limitation(erp.hosting)],
        "model": model,
        "model_name": spec.name,
        "provider": spec.provider,
        "key_label": getattr(client, "label", None),
        "key_labels": list(dict.fromkeys(getattr(client, "used", []) or [])),
        "infra_error": "; ".join(infra) or None,
        "tool_calls": [c.to_dict() for c in trace],
        "trace_full": [c.to_dict(max_result=10**6) for c in trace],  # untruncated, for transcripts
        "raw_answer": raw,  # the model's answer before evidence verification
        "tokens": usage.tokens(),
        "llm_calls": usage.calls, "rate_limit_waits": usage.rate_limit_waits,
        "rate_limit_wait_secs": round(usage.waited_secs, 1),
        "seconds": round(time.time() - t0, 2),
        "seconds_excluding_waits": round(time.time() - t0 - usage.waited_secs, 2),
        # where the time went: each LLM request (retried attempts included), the tools, and
        # starting the MCP server for this ticket (not part of "seconds": it runs before)
        "llm_seconds": round(sum(usage.call_secs), 2),
        "llm_call_seconds": list(usage.call_secs),
        "tool_seconds": round(sum(c.secs or 0 for c in trace), 2),
        "toolbox_start_seconds": getattr(toolbox, "start_seconds", None),
    })
    return out


async def diagnose_with_fallback(ticket: Ticket, toolbox, model: str | None = None,
                                 fallback_models: list[str] | tuple = (), allow_model_fallback: bool = False,
                                 **kw) -> dict:
    """diagnose() with an OPTIONAL, explicit model fallback (demo / live use only, never eval).

    Off by default: the requested model is used, and when all its keys are used up the
    DailyLimitReached error propagates (runs stop cleanly). Keys rotate only within one model
    (agent/keys.py). Only with allow_model_fallback=True and an ordered fallback_models list
    does a model whose keys are all used up (or that has no key) hand the ticket to the next
    model. The result then says so in "model_fallback", and "model" / "key_label" are those
    of the model that produced the answer."""
    if not allow_model_fallback or not fallback_models:
        out = await diagnose(ticket, toolbox, model=model, **kw)
        out["model_fallback"] = None
        return out
    chain = [model, *fallback_models]
    requested = models.resolve(model).model
    skipped = []
    for i, m in enumerate(chain):
        spec = models.resolve(m)
        try:
            out = await diagnose(ticket, toolbox, model=spec, **kw)
        except (llm.DailyLimitReached, llm.MissingKeyError) as e:
            skipped.append({"model": spec.model, "reason": keys.redact(str(e))[:200]})
            if i == len(chain) - 1:
                raise llm.DailyLimitReached("no model in the fallback list could answer: " + "; ".join(
                    f"{x['model']}: {x['reason'][:80]}" for x in skipped)) from None
            continue
        out["model_fallback"] = None if i == 0 else {
            "requested_model": requested, "used_model": out["model"], "used_key": out.get("key_label"),
            "skipped": skipped}
        if i:
            out.setdefault("notes", []).append(
                f"MODEL FALLBACK: answered by {out['model']} ({out.get('key_label') or '-'}), not the requested "
                f"{requested}: " + "; ".join(f"{x['model']} skipped ({x['reason'][:80]})" for x in skipped))
        return out


def _err_body(e: openai.APIStatusError) -> dict:
    body = e.body if isinstance(e.body, dict) else {}
    return body.get("error") if isinstance(body.get("error"), dict) else body


def _err_code(e: openai.APIStatusError) -> str:
    return str(_err_body(e).get("code") or e.status_code)


def _failed_generation(e: openai.APIStatusError) -> str:
    """Groq returns the model's rejected output in error.failed_generation."""
    return str(_err_body(e).get("failed_generation") or "")


def _recover_tool_call(gen: str, tool_names: set[str], n: int):
    """A rejected generation that is a well-formed call to a real tool, as a tool-call object."""
    try:
        obj = json.loads(gen)
    except ValueError:
        return None
    if not (isinstance(obj, dict) and obj.get("name") in tool_names):
        return None
    args = obj.get("arguments", {})
    args = args if isinstance(args, str) else json.dumps(args)
    return NS(id=f"recovered_{n}", type="function", function=NS(name=obj["name"], arguments=args))


def add_fallback_args(p) -> None:
    p.add_argument("--allow-model-fallback", action="store_true",
                   help="demo/live only: if every key of the model is used up, try --fallback-models in order")
    p.add_argument("--fallback-models", nargs="+", default=[],
                   help="ordered registry names, comma or space separated (needs --allow-model-fallback)")


def fallback_list(p, a) -> list[str]:
    names = models.split_names(a.fallback_models)
    if names and not a.allow_model_fallback:
        p.error("--fallback-models needs --allow-model-fallback (model fallback is off by default)")
    if a.allow_model_fallback and not names:
        p.error("--allow-model-fallback needs an ordered --fallback-models list")
    for n in names:
        models.resolve(n, strict=True)
    return names


def main() -> int:
    from .toolbox import MCPToolBox
    p = argparse.ArgumentParser()
    p.add_argument("title")
    p.add_argument("body")
    p.add_argument("--reporter")
    p.add_argument("--client", help="client id from data/clients.yaml (default: ERP_CLIENT or demo)")
    p.add_argument("--model", help="model name from data/models.yaml (default: GROQ_MODEL from .env)")
    add_fallback_args(p)
    a = p.parse_args()
    fallbacks = fallback_list(p, a)

    async def run():
        async with MCPToolBox(a.client) as tb:
            return await diagnose_with_fallback(Ticket(a.title, a.body, a.reporter), tb, model=a.model,
                                                fallback_models=fallbacks, allow_model_fallback=a.allow_model_fallback)

    print(json.dumps(anyio.run(run), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
