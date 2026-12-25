# bench72: where the run stands

Updated 2026-12-25T03:08:19+00:00 (UTC).

## rq-nemotron-3-ultra
- STOPPED 2026-12-23T14:35:53+00:00 at h2 H2-01: LLM call failed: PermissionDeniedError: Error code: 403 - Invalid authorization token
- limit resets about 2026-12-24T00:00:00+00:00 (UTC); resume after that (a refused key does not reset by itself: fix the key or account first).
- h2: 0/20 scored, 1 infra-failed (retried on resume), 19 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## gemini-3.8-flash
- STOPPED 2026-12-24T11:46:44+00:00 at h2 H2-02: daily limit: all 1 API key(s) have used up their daily quota for model gemini-3.8-flash; the first resets at 2026-12-25 08:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- limit resets about 2026-12-25T08:00:00+00:00 (UTC); resume after that.
- h2: 1/20 scored, 1 infra-failed (retried on resume), 18 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## gpt-oss-120b
- f2a: 20/20 scored, 0 infra-failed (retried on resume), 0 not run

## or-glm-5.3-free
- STOPPED 2026-12-25T01:11:11+00:00 at h2 H2-03: early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error
- limit resets about 2026-12-26T00:00:00+00:00 (UTC); resume after that.
- h2: 0/20 scored, 3 infra-failed (retried on resume), 17 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## or-intellect-4-free
- STOPPED 2026-12-25T01:18:47+00:00 at h2 H2-03: early stop: the first 3 tickets all ended as infrastructure failures; last: LLM call failed: RateLimitError: Error code: 429 - Provider returned error
- limit resets about 2026-12-26T00:00:00+00:00 (UTC); resume after that.
- h2: 0/20 scored, 3 infra-failed (retried on resume), 17 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## rq-gemma-4-31b
- STOPPED 2026-12-23T15:05:48+00:00 at h2 H2-01: LLM call failed: PermissionDeniedError: Error code: 403 - Invalid authorization token
- limit resets about 2026-12-24T00:00:00+00:00 (UTC); resume after that (a refused key does not reset by itself: fix the key or account first).
- h2: 0/20 scored, 1 infra-failed (retried on resume), 19 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## ollama-qwen3-4b-16k
- h2: 0/20 scored, 1 infra-failed (retried on resume), 19 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## ollama-llama3.2-3b-16k
- h2: 20/20 scored, 0 infra-failed (retried on resume), 0 not run
- f1: 12/12 scored, 0 infra-failed (retried on resume), 0 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## ollama-qwen3-4b-instruct-16k
- h2: 20/20 scored, 0 infra-failed (retried on resume), 0 not run
- f1: 12/12 scored, 0 infra-failed (retried on resume), 0 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## gpt-oss-20b
- STOPPED 2026-12-25T02:46:06+00:00 at f2a F2-09: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-20b; the first resets at 2026-12-25 03:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- limit resets about 2026-12-26T00:00:00+00:00 (UTC); resume after that.
- h2: 20/20 scored, 0 infra-failed (retried on resume), 0 not run
- f1: 12/12 scored, 0 infra-failed (retried on resume), 0 not run
- f2a: 4/20 scored, 1 infra-failed (retried on resume), 15 not run

## qwen3.8-27b
- STOPPED 2026-12-25T02:34:18+00:00 at h2 H2-08: daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-25 03:07 UTC (Groq: 05:00 PKT). Resume then with the same command.
- limit resets about 2026-12-26T00:00:00+00:00 (UTC); resume after that.
- h2: 18/20 scored, 2 infra-failed (retried on resume), 0 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## or-gpt-oss-120b
- STOPPED 2026-12-25T02:34:30+00:00 at f1 F-01: daily limit: all 1 API key(s) have used up their daily quota for model openai/gpt-oss-120b; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- limit resets about 2026-12-26T00:00:00+00:00 (UTC); resume after that.
- h2: 20/20 scored, 0 infra-failed (retried on resume), 0 not run
- f1: 0/12 scored, 1 infra-failed (retried on resume), 11 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## or-llama-3.3-70b
- STOPPED 2026-12-25T02:34:38+00:00 at h2 H2-13: daily limit: all 1 API key(s) have used up their daily quota for model meta-llama/llama-3.3-70b-instruct; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- limit resets about 2026-12-26T00:00:00+00:00 (UTC); resume after that.
- h2: 19/20 scored, 1 infra-failed (retried on resume), 0 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## or-qwen3.8-27b
- STOPPED 2026-12-25T02:34:42+00:00 at h2 H2-01: daily limit: all 1 API key(s) have used up their daily quota for model qwen/qwen3.8-27b; the first resets at 2026-12-26 00:00 UTC (Groq: 05:00 PKT). Resume then with the same command.
- limit resets about 2026-12-26T00:00:00+00:00 (UTC); resume after that.
- h2: 0/20 scored, 1 infra-failed (retried on resume), 19 not run
- f1: 0/12 scored, 0 infra-failed (retried on resume), 12 not run
- f2a: 0/20 scored, 0 infra-failed (retried on resume), 20 not run

## Resume

Scored tickets are never run again; only failed and not-run ones are tried.
A model's stop.json is cleared by --resume once its reset time has passed.

    docker compose up -d
    venv/Scripts/python.exe scripts/bench72.py --resume

One model or set only: add `--models <name>` and/or `--sets h2 f1 f2a f2b`.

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
