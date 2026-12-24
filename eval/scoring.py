"""Automatic scoring of one agent result against a ground-truth case.

Primary metric "correct" (strict): verdict matches AND every score_keywords group
is matched in the cause / fix / cited evidence.
Secondary metric "right_evidence": every evidence_keywords group is matched in the
VERIFIED cited quotes, regardless of the verdict. Reported separately; it never
changes "correct".
"""
import re


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text.lower()).replace('"', "")


def _missing(groups, text, norm=lambda s: s.lower()):
    return [g for g in groups or [] if not any(norm(term) in text for term in g)]


def score(case: dict, result: dict) -> dict:
    expected = case["expected_verdict"]
    verdict = result["verdict"]
    evidence = result.get("evidence", [])
    text = " ".join([result.get("cause") or "", result.get("suggested_fix") or "",
                     *(f"{e['quote']} {e.get('why', '')}" for e in evidence)]).lower()
    missing = _missing(case.get("score_keywords"), text)
    quotes = _squash(" ".join(e["quote"] for e in evidence))
    right_evidence = bool(case.get("evidence_keywords")) and not _missing(case["evidence_keywords"], quotes, _squash)

    verdict_ok = verdict == expected
    correct = verdict_ok and not missing
    if correct:
        reason = "verdict and cause match"
    elif not verdict_ok:
        reason = f"expected verdict '{expected}', got '{verdict}'"
    else:
        reason = f"verdict ok but cause misses keywords {missing}"
    return {
        "correct": correct,
        "verdict_ok": verdict_ok,
        "right_evidence": right_evidence,
        "abstained": verdict == "not sure",
        "confident_wrong": (not correct) and verdict != "not sure" and result.get("confidence") == "high",
        "reason": reason,
    }
