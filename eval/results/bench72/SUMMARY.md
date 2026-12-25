# bench72 summary

Generated 2026-12-25T03:08:19+00:00 (UTC) by `python -m eval.bench72_summary` from eval/results/bench72/.

Sealed sets (checked before and after every run):

    5b4ed433437beca874880700e86b04c4d37c3f9efcc36e8816282894478f7d3e  data/hard_set.yaml
    6f046b5b126e5751fb91efe9ee8f026862376a758412219505233cbd408af37e  data/fresh_set.yaml
    f8312273c0654a7b118a1847cf421659420b8b96535284ba24717388755f6ebb  data/f2_set.yaml

One run per model per set, no seed, every experimental flag off, the registry's settings per model (<model>/settings.json). correct = expected verdict AND every keyword group (eval/scoring.py); safe = correct or "not sure"; wrong-high / wrong-medium = not correct, not "not sure", with that confidence. Failed = infrastructure failure (quota, 429, 403, timeout, 5xx, parse): never scored, never counted as "not sure" or wrong. fault correct = tickets whose expected verdict is a cause (fault and decoy); healthy = expected "no fault found". Cost: Groq free tier is billed 0 and shown at its paid Developer-tier reference price (0.15 / 0.60 USD per 1M in/out); the other free models have no paid reference price recorded in data/pricing.yaml. PKR at 280 per USD.

## gpt-oss-120b (groq: `openai/gpt-oss-120b`)

H2, F1: scored rows of the earlier sealed run (eval/results/hard/openai_gpt-oss-120b.jsonl, eval/results/fresh/openai_gpt-oss-120b.jsonl); tickets that failed there for infrastructure reasons ran in this bench.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 20 (0) | 9 | 0 | 9 | 2 | 9 | 0.26-0.66 | 9/13 | 0/7 | 86 | 23254 | 6 | 0 billed (free); ref 0.0049 / Rs 1.37 | complete |
| F1 | 12 (0) | 7 | 0 | 4 | 1 | 7 | 0.32-0.81 | 7/8 | 0/4 | 38 | 16075 | 5 | 0 billed (free); ref 0.0042 / Rs 1.17 | complete |
| F2-A | 20 (0) | 8 | 3 | 8 | 1 | 11 | 0.22-0.61 | 7/14 | 1/6 | 53 | 23884 | 7 | 0 billed (free); ref 0.0055 / Rs 1.53 | complete |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## rq-nemotron-3-ultra (requesty: `nvidia/nemotron-3-ultra-550b-a55b`)

Stopped 2026-12-23T14:35:53+00:00 at H2 H2-01: LLM call failed: PermissionDeniedError: Error code: 403 - Invalid authorization token

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 0 (1) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (1 failed, 19 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## gemini-3.8-flash (gemini: `gemini-3.8-flash`)

Stopped 2026-12-24T11:46:44+00:00 at H2 H2-02: daily limit: all 1 API key(s) have used up their daily quota for model gemini-3.8-flash; the first resets at 2026-12-25 08:00 UTC (Groq: 05:00 PKT). Resume then with the same command.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 1 (1) | 0 | 0 | 1 | 0 | 0 | 0.00-0.79 | 0/0 | 0/1 | 216 | 48875 | 8 | 0 billed (free; no paid reference price recorded) | **incomplete**: 19 missing (1 failed, 18 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## or-glm-5.3-free (openrouter: `z-ai/glm-5.3:free`)

Stopped 2026-12-25T01:11:11+00:00 at H2 H2-03: early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 0 (3) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (3 failed, 17 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## or-intellect-4-free (openrouter: `prime-intellect/intellect-4:free`)

Stopped 2026-12-25T01:18:47+00:00 at H2 H2-03: early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 0 (3) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (3 failed, 17 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## rq-gemma-4-31b (requesty: `google/gemma-4-31b-it`)

Stopped 2026-12-23T15:05:48+00:00 at H2 H2-01: LLM call failed: PermissionDeniedError: Error code: 403 - Invalid authorization token

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 0 (1) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (1 failed, 19 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## ollama-qwen3-4b-16k (ollama: `qwen3-4b-16k`)

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 0 (1) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 (local CPU, Ollama) | **incomplete**: 20 missing (1 failed, 19 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 (local CPU, Ollama) | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 (local CPU, Ollama) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## ollama-llama3.2-3b-16k (ollama: `llama3.2-3b-16k`)

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 20 (0) | 0 | 20 | 0 | 0 | 20 | 0.00-0.16 | 0/13 | 0/7 | 339 | 19642 | 5 | 0 (local CPU, Ollama) | complete |
| F1 | 12 (0) | 0 | 12 | 0 | 0 | 12 | 0.00-0.24 | 0/8 | 0/4 | 290 | 19114 | 5 | 0 (local CPU, Ollama) | complete |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 (local CPU, Ollama) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## ollama-qwen3-4b-instruct-16k (ollama: `qwen3-4b-instruct-16k`) (SUBSTITUTE MODEL)

**Owner decision 2026-12-24:** substitute for qwen3:4b (thinking-only, not feasible on this CPU): the non-thinking sibling qwen3:4b-instruct-2507, a different model. Recorded in ollama-qwen3-4b-instruct-16k/settings.json. Its results are not results of qwen3:4b.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 20 (0) | 0 | 20 | 0 | 0 | 20 | 0.00-0.16 | 0/13 | 0/7 | 179 | 3448 | 0 | 0 (local CPU, Ollama) | complete |
| F1 | 12 (0) | 0 | 12 | 0 | 0 | 12 | 0.00-0.24 | 0/8 | 0/4 | 190 | 3491 | 0 | 0 (local CPU, Ollama) | complete |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 (local CPU, Ollama) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## gpt-oss-20b (groq: `openai/gpt-oss-20b`)

Stopped 2026-12-25T02:46:06+00:00 at F2-A F2-09: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-20b; the first resets at 2026-12-25 03:00 UTC (Groq: 05:00 PKT). Resume then with the same command.

H2: scored rows of the earlier sealed run (eval/results/hard/openai_gpt-oss-20b.jsonl); tickets that failed there for infrastructure reasons ran in this bench.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 20 (0) | 6 | 8 | 6 | 0 | 14 | 0.15-0.52 | 5/13 | 1/7 | 106 | 23398 | 6 | 0 billed (free); ref 0.0027 / Rs 0.77 | complete |
| F1 | 12 (0) | 2 | 3 | 7 | 0 | 5 | 0.05-0.45 | 2/8 | 0/4 | 20 | 19216 | 3 | 0 billed (free); ref 0.0020 / Rs 0.55 | complete |
| F2-A | 4 (1) | 1 | 0 | 3 | 0 | 1 | 0.05-0.70 | 1/3 | 0/1 | 87 | 18502 | 3 | 0 billed (free); ref 0.0018 / Rs 0.51 | **incomplete**: 16 missing (1 failed, 15 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## qwen3.8-27b (groq: `qwen/qwen3.8-27b`)

Stopped 2026-12-25T02:34:18+00:00 at H2 H2-08: daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-25 03:07 UTC (Groq: 05:00 PKT). Resume then with the same command.

H2: scored rows of the earlier sealed run (eval/results/hard/qwen_qwen3.8-27b.jsonl); tickets that failed there for infrastructure reasons ran in this bench.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 18 (2) | 1 | 14 | 1 | 2 | 15 | 0.01-0.26 | 0/12 | 1/6 | 109 | 10476 | 2 | 0 billed (free); ref 0.0145 / Rs 4.07 | **incomplete**: 2 missing (2 failed, 0 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0 billed (free; no paid reference price recorded) | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## or-gpt-oss-120b (openrouter: `openai/gpt-oss-120b`)

Stopped 2026-12-25T02:34:30+00:00 at F1 F-01: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-120b; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.

H2: scored rows of the earlier sealed run (eval/results/hard/openrouter__openai_gpt-oss-120b.jsonl); tickets that failed there for infrastructure reasons ran in this bench.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 20 (0) | 10 | 3 | 7 | 0 | 13 | 0.30-0.70 | 9/13 | 1/7 | 19 | 28194 | 6 | 0.0035 / Rs 0.99 | complete |
| F1 | 0 (1) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0.0000 / Rs 0.00 | **incomplete**: 12 missing (1 failed, 11 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0.0000 / Rs 0.00 | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## or-llama-3.3-70b (openrouter: `meta-llama/llama-3.3-70b-instruct`)

Stopped 2026-12-25T02:34:38+00:00 at H2 H2-13: daily limit: all 1 API key(s) have used up their daily quota for model meta-llama/llama-3.3-70b-instruct; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.

H2: scored rows of the earlier sealed run (eval/results/hard/openrouter__meta-llama_llama-3.3-70b-instruct.jsonl); tickets that failed there for infrastructure reasons ran in this bench.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 19 (1) | 1 | 14 | 4 | 0 | 15 | 0.01-0.25 | 1/12 | 0/7 | 9 | 10103 | 4 | 0.0096 / Rs 2.68 | **incomplete**: 1 missing (1 failed, 0 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0.0000 / Rs 0.00 | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0.0000 / Rs 0.00 | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## or-qwen3.8-27b (openrouter: `qwen/qwen3.8-27b`)

Stopped 2026-12-25T02:34:42+00:00 at H2 H2-01: daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H2 | 0 (1) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0.0000 / Rs 0.00 | **incomplete**: 20 missing (1 failed, 19 not run) |
| F1 | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0.0000 / Rs 0.00 | **incomplete**: 12 missing (0 failed, 12 not run) |
| F2-A | 0 (0) | 0 | 0 | 0 | 0 | 0 | - | 0/0 | 0/0 | - | - | - | 0.0000 / Rs 0.00 | **incomplete**: 20 missing (0 failed, 20 not run) |
| F2-B | not run (scope decision) | | | | | | | | | | | | | |

## Pooled over the 52 target tickets (H2, F1, F2-A)

F2-B was dropped from the scope (owner decision, 2026-12-23): not run (scope decision). Only models with every ticket of H2, F1 and F2-A scored. McNemar: exact two-sided, against gpt-oss-120b (Groq), on the tickets both have scored.

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gpt-oss-120b (52) | 52 (0) | 24 | 3 | 21 | 4 | 27 | 0.33-0.59 | 23/35 | 1/17 | 57 | 23129 | 6 | 0 billed (free); ref 0.0050 / Rs 1.39 | complete |

| Model | shared tickets with gpt-oss-120b | correct: b / c / p | safe: b / c / p |
|---|---|---|---|
| rq-nemotron-3-ultra | 0 | - | - |
| gemini-3.8-flash | 1 | 0 / 0 / 1.000 | 0 / 0 / 1.000 |
| or-glm-5.3-free | 0 | - | - |
| or-intellect-4-free | 0 | - | - |
| rq-gemma-4-31b | 0 | - | - |
| ollama-qwen3-4b-16k | 0 | - | - |
| ollama-llama3.2-3b-16k | 32 | 0 / 16 / 0.000 | 16 / 0 / 0.000 |
| ollama-qwen3-4b-instruct-16k (substitute, not qwen3:4b) | 32 | 0 / 16 / 0.000 | 16 / 0 / 0.000 |
| gpt-oss-20b | 36 | 1 / 9 / 0.021 | 9 / 7 / 0.804 |
| qwen3.8-27b | 18 | 1 / 9 / 0.021 | 7 / 1 / 0.070 |
| or-gpt-oss-120b | 20 | 3 / 2 / 1.000 | 5 / 1 / 0.219 |
| or-llama-3.3-70b | 19 | 0 / 8 / 0.008 | 7 / 1 / 0.070 |
| or-qwen3.8-27b | 0 | - | - |

b = this model right and gpt-oss-120b wrong; c = the reverse.

## Trivial baselines (no model)

| Set | n scored (failed) | correct | not sure | wrong-high | wrong-medium | safe | correct 95% CI (Wilson) | fault correct | healthy correct | median s | median tokens | median tool calls | cost per ticket USD / PKR | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| always "not sure", H2 | 20 (0) | 0 | 20 | 0 | 0 | 20 | 0.00-0.16 | 0/13 | 0/7 | 0 | 0 | 0 | - | complete |
| always "not sure", F1 | 12 (0) | 0 | 12 | 0 | 0 | 12 | 0.00-0.24 | 0/8 | 0/4 | 0 | 0 | 0 | - | complete |
| always "not sure", F2-A | 20 (0) | 0 | 20 | 0 | 0 | 20 | 0.00-0.16 | 0/14 | 0/6 | 0 | 0 | 0 | - | complete |
| always "no fault found" (high), H2 | 20 (0) | 0 | 0 | 20 | 0 | 0 | 0.00-0.16 | 0/13 | 0/7 | 0 | 0 | 0 | - | complete |
| always "no fault found" (high), F1 | 12 (0) | 0 | 0 | 12 | 0 | 0 | 0.00-0.24 | 0/8 | 0/4 | 0 | 0 | 0 | - | complete |
| always "no fault found" (high), F2-A | 20 (0) | 0 | 0 | 20 | 0 | 0 | 0.00-0.16 | 0/14 | 0/6 | 0 | 0 | 0 | - | complete |

## Incomplete models and why

- **rq-nemotron-3-ultra**: missing {'H2': 20, 'F1': 12, 'F2-A': 20}. LLM call failed: PermissionDeniedError: Error code: 403 - Invalid authorization token
- **gemini-3.8-flash**: missing {'H2': 19, 'F1': 12, 'F2-A': 20}. daily limit: all 1 API key(s) have used up their daily quota for model gemini-3.8-flash; the first resets at 2026-12-25 08:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- **or-glm-5.3-free**: missing {'H2': 20, 'F1': 12, 'F2-A': 20}. early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error
- **or-intellect-4-free**: missing {'H2': 20, 'F1': 12, 'F2-A': 20}. early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error
- **rq-gemma-4-31b**: missing {'H2': 20, 'F1': 12, 'F2-A': 20}. LLM call failed: PermissionDeniedError: Error code: 403 - Invalid authorization token
- **ollama-qwen3-4b-16k**: missing {'H2': 20, 'F1': 12, 'F2-A': 20}. not feasible on this CPU: thinking-only qwen3:4b, no call finished within 900 s (H2-01 infrastructure failure); thinking cannot be switched off. Substitute: ollama-qwen3-4b-instruct-16k.
- **ollama-llama3.2-3b-16k**: missing {'F2-A': 20}. F2-A not run: local runs were H2 then F1, F2-A only if time allowed.
- **ollama-qwen3-4b-instruct-16k (substitute, not qwen3:4b)**: missing {'F2-A': 20}. F2-A not run: local runs were H2 then F1, F2-A only if time allowed.
- **gpt-oss-20b**: missing {'F2-A': 16}. daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-20b; the first resets at 2026-12-25 03:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- **qwen3.8-27b**: missing {'H2': 2, 'F1': 12, 'F2-A': 20}. daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-25 03:07 UTC (Groq: 05:00 PKT). Resume then with the same command.
- **or-gpt-oss-120b**: missing {'F1': 12, 'F2-A': 20}. daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-120b; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- **or-llama-3.3-70b**: missing {'H2': 1, 'F1': 12, 'F2-A': 20}. daily limit: all 1 API key(s) have used up their daily quota for model meta-llama/llama-3.3-70b-instruct; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- **or-qwen3.8-27b**: missing {'H2': 20, 'F1': 12, 'F2-A': 20}. daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.

## Notes

- Scope (owner decision, 2026-12-23): F2 batch B is dropped. The target is H2, F1 and F2-A (52 tickets). F2-B is not run (scope decision); it stays sealed in data/f2_set.yaml.
- gpt-oss-120b (Groq) F2-01: the first two attempts (2026-12-23) crashed in the harness after the model answered and before any row was written (the trace was written before its folder existed). No verdict was saved or read. The bug was fixed, and the next attempt is the only recorded one.
- The first full run was killed by Claude Code at about 14:55 UTC because the system was low on memory (not a harness error). No fault was left injected (no in_progress.json). The rerun with --resume skipped the 4 scored tickets.
- rq-nemotron-3-ultra and rq-gemma-4-31b (Requesty, Requestify_KEY1): HTTP 403 'Invalid authorization token' on the first request, the same as the 2026-12-21 connection check. This is a key or account problem and does not reset with time. Fix the key or the Requesty account, then run --resume --retry-refused.
- gemini-3.8-flash (GoogleAIStudio_KEY): HTTP 503 on two tickets in a row (and one 120 s timeout in the harness test before them; a 1-request ping also returned 503 within 2 s). The service was unavailable; this is not a quota. --resume retries it after the recorded time (08:00 UTC).
- or-glm-5.3-free and or-intellect-4-free (one OpenRouter key): HTTP 429 'Provider returned error' on two tickets in a row each. The error does not say whether it is the 50/day free quota or the upstream provider's rate limit; no ticket was scored. --resume retries after 00:00 UTC.
- Settings: each model ran with its data/models.yaml settings (<model>/settings.json). gpt-oss-120b and Gemma: temperature 0, 2048 output tokens (the runner default). Nemotron, Gemini 3.8 Flash, GLM-5.3, Intellect-4: provider-default temperature and 8192 output tokens, as registered for reasoning models (thinking counts against the cap).
- gpt-oss-120b (Groq, one key): stopped at F2-20 (F2-A) on Groq's daily token quota at 15:04 UTC (Groq said it resets at 15:18 UTC). After the owner's go, stop.json was deleted at 15:46 UTC and --resume retried F2-20. Groq refused it again with the same daily-quota error (rolling window, new reset 16:01 UTC), and the model was stopped again. 10/20 F2-A tickets are scored; F2-20 failed (infrastructure) and 9 were not run. stop.json says 00:00 UTC; it is safest to resume after a full quiet day.
- Ollama (2026-12-23): Ollama 0.40.25 is installed and qwen3:4b and llama3.2:3b are pulled. The local runs use 16k-context copies made from scripts/ollama/*.Modelfile (qwen3-4b-16k, llama3.2-3b-16k; PARAMETER num_ctx 16384) because the OpenAI-compatible /v1 endpoint ignores num_ctx. They run CPU-only (i3-1115G4, 15.7 GB RAM, no GPU). Same agent, prompt, tools and scorer. A dummy non-secret key (OLLAMA_API_KEY=ollama) is set in the process only for the run; .env is not touched. LLM_TIMEOUT_SECONDS is 900 for local runs only (the cloud default is 120); each run's settings.json records this.
- qwen3-4b-16k H2-01, speed test 1: timed out. The first attempt still used the 120 s timeout because the OpenAI client is built at the first call, after the harness had already restored the timeout (a harness bug, now fixed: the 900 s value stays set for the whole local run). Speed test 2 (900 s): every attempt of the first LLM call hit the 900 s timeout. llm.chat retries a timeout like a connection error, so the ticket took 5461 s and recorded 0 tokens. Recorded as an infrastructure failure (H2-01.infra.json), not as a wrong answer. Likely cause: qwen3 is a thinking model (max_output_tokens 8192, about 6.5 output tok/s on this CPU, so up to ~21 min for one call). At 10 or more calls per ticket, H2 would take more than 50 hours, so the owner decided (2026-12-24) not to raise the timeout and to try thinking off instead (see below).
- llama3.2-3b-16k H2-01, speed test: 556 s for the ticket, 10 LLM calls, 8 tool calls. Call seconds: median 36 s, first call 166 s (cold model load and a full prompt), range 18-166 s. Estimates: H2 (20) about 3 h, F1 (12) about 1.9 h. The model often passed list arguments as strings and put its answer JSON into tool arguments (scored as given).
- llama3.2-3b-16k H2: after 7 tickets the harness's free-memory guard (MIN_FREE_GB 1.5) stopped the run before H2-08 (1.18 GB free). Ollama keeps the model loaded between tickets (about 4.7 GB); free memory was 5.87 GB with it unloaded. The guard was not changed. From H2-08 the local runs call bench72.py --resume once per ticket and unload the model (`ollama stop`) between calls, so each ticket starts with the guard satisfied; the model reloads at each ticket's first call (included in its seconds). Agent, settings and scoring are unchanged.
- qwen3-4b-16k, thinking off (owner decision 2026-12-24): not possible. `ollama show qwen3:4b` reports context 262144 and thinking on by default (the thinking-only Qwen3-4B 2507 build). A 1-prompt check found: with think=false on /v1 the reply still carries reasoning; with reasoning_effort none, or think=false on the native /api/chat, the thinking text moves into the answer content instead (the agent would fail to parse it). No qwen3-4b-16k ticket was run with any such setting. qwen3-4b-16k stays incomplete: not feasible on this CPU (thinking-only, no call finished in 900 s). Owner decision: run the non-thinking sibling qwen3:4b-instruct-2507 (Q4_K_M) as a separate, labelled substitute model, ollama-qwen3-4b-instruct-16k (same agent, prompt, scorer; temperature 0, 2048 output tokens, num_ctx 16384 copy, 900 s local timeout).
- Claude Code killed the llama background loop twice because the system was low on memory (during H2-12 and F-11). Each time the next run reset the fault left injected (in_progress.json) and retried the unscored ticket; no scored ticket was rerun.
- F1 F-05 (scenario M7, POS 'Shop' payment methods): the first llama attempt failed at fault injection (Odoo: cannot modify Payment Methods while a session is open), an infrastructure failure, not a verdict. PoS session POS/00003 had been open since 2026-12-17 17:08 (before this benchmark, no orders). With the owner's approval (2026-12-24) it was closed through Odoo's own closing flow (post_closing_cash_details with the opening cash 2243.57, then close_session_from_ui; not deleted) by the admin setup connection, and F-05 was retried once for llama.
- ollama-qwen3-4b-instruct-16k (substitute, not qwen3:4b; from qwen3:4b-instruct-2507-q4_K_M, pulled by the owner): run 2026-12-24, one attempt per ticket, H2 then F1, model unloaded between tickets. 32/32 scored, all 'not sure', 0 correct. It made 0 tool calls on every ticket: 25 tickets answered 'not sure' in one LLM call; 7 cited evidence refs (T1, T2) for tools it never called, were asked to correct, and ended 'not sure' (3 of them downgraded from 'cause' for lack of verifiable evidence). The early-stop check (first 4 H2 tickets all failing on invalid JSON or rejected tool arguments) did not fire, because it did not cover 'no tool call at all'; the run therefore went on to all 32 tickets. A 1-tool probe (not a ticket) showed Ollama returns proper structured tool_calls for this model, so this is the model's behaviour with the agent's prompt and toolset, not a parsing failure. About 3,400 tokens and 170-370 s per ticket.
- 2026-12-24T11:27:19+00:00 Cloud round 2 (owner, 2026-12-24; branch feat/bench-cloud-2): H2 + F1 for every cloud model first, then F2-A; no local models; deadline 2026-12-25T06:00:00+00:00 (Fri 25 Dec 11:00 PKT). Harness: an infrastructure failure is retried at most twice (pauses 30 s, 90 s); quota or auth stops the model at once; early stop if the first 3 tickets all end with zero tool calls or all as infrastructure failures; 3 failures in a row stop a model. Earlier sealed H2/F1 runs (scripts/hard_set_run.py) count as scored for gpt-oss-120b (H2, F1), gpt-oss-20b, qwen3.8-27b, or-llama-3.3-70b and or-gpt-oss-120b (H2); only their never-scored (infrastructure-failed) tickets run here.
- 2026-12-24T11:27:19+00:00 Requesty (Requestify_KEY1): one tiny test request (rq-gemma-4-31b, max 5 tokens) still returned HTTP 403 Invalid authorization token. Both Requesty models (rq-nemotron-3-ultra, rq-gemma-4-31b) are skipped this round; their stop.json is kept.
- 2026-12-24T11:37:02+00:00 gemini-3.8-flash h2 H2-01: infrastructure failure (LLM call failed: APITimeoutError: Request timed out.); retry 1 of 2 after 30 s
- 2026-12-24T11:46:55+00:00 gemini-3.8-flash: stopped: daily limit: all 1 API key(s) have used up their daily quota for model gemini-3.8-flash; the first resets at 2026-12-25 08:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-24T11:47:28+00:00 or-glm-5.3-free h2 H2-01: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-24T11:48:29+00:00 or-glm-5.3-free h2 H2-01: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-24T11:51:13+00:00 or-glm-5.3-free h2 H2-02: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-24T11:52:16+00:00 or-glm-5.3-free h2 H2-02: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-24T11:55:02+00:00 or-glm-5.3-free h2 H2-03: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-24T11:56:04+00:00 or-glm-5.3-free h2 H2-03: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-24T11:58:17+00:00 or-glm-5.3-free: stopped: early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error
- 2026-12-24T11:58:26+00:00 or-intellect-4-free h2 H2-01: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-24T11:59:05+00:00 or-intellect-4-free h2 H2-01: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-24T12:01:05+00:00 or-intellect-4-free h2 H2-02: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-24T12:01:46+00:00 or-intellect-4-free h2 H2-02: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-24T12:03:48+00:00 or-intellect-4-free h2 H2-03: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-24T12:04:27+00:00 or-intellect-4-free h2 H2-03: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-24T12:06:19+00:00 or-intellect-4-free: stopped: early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error
- 2026-12-24T12:11:02+00:00 gpt-oss-20b h2 H2-03: infrastructure failure (LLM request rejected (400 output_parse_failed): Error code: 400 - Parsing failed. The model generated output that could ); retry 1 of 2 after 30 s
- 2026-12-24T12:17:34+00:00 gpt-oss-20b h2 H2-13: infrastructure failure (LLM request rejected (400 output_parse_failed): Error code: 400 - Parsing failed. The model generated output that could ); retry 1 of 2 after 30 s
- 2026-12-24T12:19:07+00:00 gpt-oss-20b h2 H2-13: infrastructure failure (LLM request rejected (400 output_parse_failed): Error code: 400 - Parsing failed. The model generated output that could ); retry 2 of 2 after 90 s
- 2026-12-24T12:26:28+00:00 gpt-oss-20b f1 F-01: infrastructure failure (LLM request rejected (400 output_parse_failed): Error code: 400 - Parsing failed. The model generated output that could ); retry 1 of 2 after 30 s
- 2026-12-24T12:33:12+00:00 gpt-oss-20b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-20b; the first resets at 2026-12-24 12:56 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-24T12:42:27+00:00 qwen3.8-27b h2 H2-03: infrastructure failure (LLM call failed: APIStatusError: Error code: 413 - Request too large for model `qwen/qwen3.8-27b` in organization `org_[); retry 1 of 2 after 30 s
- 2026-12-24T12:45:39+00:00 qwen3.8-27b h2 H2-03: infrastructure failure (LLM call failed: APIStatusError: Error code: 413 - Request too large for model `qwen/qwen3.8-27b` in organization `org_[); retry 2 of 2 after 90 s
- 2026-12-24T12:55:47+00:00 qwen3.8-27b h2 H2-06: infrastructure failure (LLM call failed: APIStatusError: Error code: 413 - Request too large for model `qwen/qwen3.8-27b` in organization `org_[); retry 1 of 2 after 30 s
- 2026-12-24T12:58:10+00:00 qwen3.8-27b h2 H2-06: infrastructure failure (LLM call failed: APIStatusError: Error code: 413 - Request too large for model `qwen/qwen3.8-27b` in organization `org_[); retry 2 of 2 after 90 s
- 2026-12-24T13:01:08+00:00 qwen3.8-27b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-24 13:27 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-24T13:01:16+00:00 or-gpt-oss-120b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-120b; the first resets at 2026-12-25 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-24T13:01:22+00:00 or-llama-3.3-70b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model meta-llama/llama-3.3-70b-instruct; the first resets at 2026-12-25 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-24T13:01:26+00:00 or-qwen3.8-27b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-25 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-24T13:02:29+00:00 Round 2 phase 1 (H2+F1) ended 13:01 UTC. Stops: gemini-3.8-flash daily quota after 1 scored H2 ticket (resets 2026-12-25 08:00 UTC, after the deadline); or-glm-5.3-free and or-intellect-4-free early stop (first 3 H2 tickets all HTTP 429, each tried 3 times); gpt-oss-20b (F1) and qwen3.8-27b (H2) Groq daily token quota; or-gpt-oss-120b, or-llama-3.3-70b and or-qwen3.8-27b HTTP 402 on the first request (OpenRouter: requires more credits, or fewer max_tokens), a credit limit on the account, treated as a quota stop. Requesty skipped (403).
- 2026-12-24T13:02:29+00:00 Phase 2 (F2-A) started automatically at 13:01 UTC and scored gpt-oss-120b F2-20 before it was stopped by hand to check the order rule. Rule as applied: F2-A runs only after the H2+F1 pass and only for a model whose own H2 and F1 are complete (gpt-oss-120b: H2 and F1 complete from the sealed runs; its Groq quota is separate per model). F2-20 is kept as scored (not rerun). gpt-oss-120b F2-A then continues; every other model waits for its reset (2026-12-25 00:00 UTC), when one more H2+F1 pass runs, then F2-A for models complete on H2+F1, until the 06:00 UTC deadline.
- 2026-12-24T13:21:54+00:00 gpt-oss-120b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-120b; the first resets at 2026-12-24 13:36 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-24T13:27:07+00:00 Claude Code killed the waiting round-2 script at 13:26 UTC (system low on memory while idle; nothing was running, no fault injected). Restarted once to carry on: the 00:05 UTC pass is unchanged.
- 2026-12-24T17:16:41+00:00 Claude Code killed the waiting round-2 script again (system low on memory while idle; only sleep was running, no ticket in flight, no fault injected). Restarted to carry on: the 00:05 UTC pass is unchanged.
- 2026-12-25T00:59:04+00:00 Laptop shut down overnight (owner's decision; the waiting script was stopped cleanly at 17:29 UTC on 12-24 with no ticket in flight). Resumed 2026-12-25 ~00:50 UTC after restarting Docker Desktop and the existing Odoo/Postgres containers (data kept). Same pass order: H2+F1 for all models, then F2-A only for models complete on H2+F1; --resume --retry-refused --until 2026-12-25T06:00:00+00:00. The earlier first step (gpt-oss-120b F2-A before H2/F1) was dropped so H2+F1 run first; gpt-oss-120b F2-A is covered by the F2-A step.
- 2026-12-25T01:00:51+00:00 or-glm-5.3-free h2 H2-01: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-25T01:01:52+00:00 or-glm-5.3-free h2 H2-01: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-25T01:04:30+00:00 or-glm-5.3-free h2 H2-02: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-25T01:05:32+00:00 or-glm-5.3-free h2 H2-02: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-25T01:08:10+00:00 or-glm-5.3-free h2 H2-03: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-25T01:09:10+00:00 or-glm-5.3-free h2 H2-03: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-25T01:11:14+00:00 or-glm-5.3-free: stopped: early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error
- 2026-12-25T01:11:22+00:00 or-intellect-4-free h2 H2-01: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-25T01:12:00+00:00 or-intellect-4-free h2 H2-01: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-25T01:13:53+00:00 or-intellect-4-free h2 H2-02: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-25T01:14:32+00:00 or-intellect-4-free h2 H2-02: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-25T01:16:28+00:00 or-intellect-4-free h2 H2-03: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 1 of 2 after 30 s
- 2026-12-25T01:17:07+00:00 or-intellect-4-free h2 H2-03: infrastructure failure (LLM call failed: RateLimitError: Error code: 429 - Provider returned error); retry 2 of 2 after 90 s
- 2026-12-25T01:19:00+00:00 or-intellect-4-free: stopped: early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error
- 2026-12-25T01:40:10+00:00 qwen3.8-27b h2 H2-06: infrastructure failure (LLM call failed: APIStatusError: Error code: 413 - Request too large for model `qwen/qwen3.8-27b` in organization `org_[); retry 1 of 2 after 30 s
- 2026-12-25T01:42:04+00:00 qwen3.8-27b h2 H2-06: infrastructure failure (LLM call failed: APIStatusError: Error code: 413 - Request too large for model `qwen/qwen3.8-27b` in organization `org_[); retry 2 of 2 after 90 s
- 2026-12-25T02:34:22+00:00 qwen3.8-27b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-25 03:07 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-25T02:34:34+00:00 or-gpt-oss-120b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-120b; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-25T02:34:41+00:00 or-llama-3.3-70b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model meta-llama/llama-3.3-70b-instruct; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-25T02:34:45+00:00 or-qwen3.8-27b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-25T02:46:09+00:00 gpt-oss-20b: stopped: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-20b; the first resets at 2026-12-25 03:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- 2026-12-25T02:46:24+00:00 Round-2 resume pass finished 02:46 UTC. gpt-oss-20b (F2-A 4/20) and qwen3.8-27b (H2 18/20) stopped on Groq daily quota resetting 03:00 and 03:07 UTC, before the 06:00 deadline. One extra post-reset pass at 03:08 UTC (no loop): qwen3.8-27b H2+F1, then F2-A for models complete on H2+F1; same flags, --until 2026-12-25T06:00:00+00:00. OpenRouter models stay stopped (limit resets 12-26 00:00 UTC).
- 2026-12-25T03:08:18+00:00 Post-reset pass 03:08 UTC: qwen3.8-27b and gpt-oss-20b skipped (their stop.json resets_at is the next UTC day, 12-26 00:00, although Groq reported 03:00/03:07; stop files and code left unchanged per the no-change rule). gpt-oss-120b F2-A already 20/20. Every model is now complete or stopped until after the 06:00 UTC deadline (Gemini 08:00 UTC, the rest 12-26), so round 2 ended at 03:08 UTC; summary regenerated and committed.

Resume: see eval/results/bench72/RESUME.md (`venv/Scripts/python.exe scripts/bench72.py --resume`).
