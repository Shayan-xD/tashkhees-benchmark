# Tashkhees benchmark

Companion repository for the paper 'Tashkhees: A Read-Only LLM Agent for Evidence-Grounded ERP Fault Diagnosis with Human Approval' (UET Lahore, MS AI, Generative AI AI-515). All tickets are synthetic; no real customer data is included.

Parts of the code and tickets were written with an AI coding assistant (Claude Code, Anthropic) and reviewed by the authors; see the paper's Acknowledgment.

## Folder map

| Path | What |
|---|---|
| `data/` | The three sealed ticket sets (`hard_set.yaml` = H2, `fresh_set.yaml` = F1, `f2_set.yaml` = F2) with their `.sha256` files; the model registry (`models.yaml`), prices (`pricing.yaml`) and the Odoo client entry (`clients.yaml`, variable names only); the synthetic classifier tickets (`tickets/`) and the SLM splits (`slm/`) |
| `agent/` | The agent used in every run: tool-use loop, system prompt, evidence verifier and answer schema, model registry and LLM client |
| `mcp_server/` | The read-only MCP server and its tools, and the read-only Odoo client (allow-list of read methods and models) |
| `eval/` | Scorer (`scoring.py`), bench summary (`bench72_summary.py`), `bench72.sha256` (all three sealed hashes) and `results/` |
| `scripts/` | Bench runner (`bench72.py`), H2/F1 runner (`hard_set_run.py`), fault injectors (`inject_faults.py`, `hard_set_inject.py`, `f2_inject.py`), admin helper, database and read-only-user setup, Ollama Modelfiles |
| `classifiers/` | Ticket-classifier benchmark and the small-model evaluation helpers |
| `slm/` | Small-model (SLM) fine-tuning experiment (script and Colab notebook) |
| `docs/` | `F2_SPEC.md` (how F2 was built) and `F2_SEAL.md` (the seal and its keyword fixes) |
| `odoo/config/odoo.conf` | Odoo config template with a placeholder master password |
| `docker-compose.yml` | Odoo 17 Community + PostgreSQL 15, bound to 127.0.0.1 |

## Sealed sets

| Set | File | Tickets | SHA-256 |
|---|---|---|---|
| H2 | `data/hard_set.yaml` | 20 | `5b4ed433437beca874880700e86b04c4d37c3f9efcc36e8816282894478f7d3e` |
| F1 | `data/fresh_set.yaml` | 12 | `6f046b5b126e5751fb91efe9ee8f026862376a758412219505233cbd408af37e` |
| F2 | `data/f2_set.yaml` | 40 (batch A 20, batch B 20) | `f8312273c0654a7b118a1847cf421659420b8b96535284ba24717388755f6ebb` |

Verify (the hash is of the raw bytes; `.gitattributes` keeps git from changing line endings):

    Get-FileHash -Algorithm SHA256 data\hard_set.yaml      # PowerShell (also fresh_set.yaml, f2_set.yaml)
    sha256sum -c eval/bench72.sha256                       # Linux / Git Bash: all three at once

The sealing commit dates (H2 2026-12-12, F1 2026-12-14, F2 2026-12-23) are from the private development
repository and are available on request.

## Reproduce

1. Start Odoo 17 and PostgreSQL: copy `odoo/config/odoo.conf` to `odoo/config/odoo.local.conf`, replace
   `CHANGE_ME_PLACEHOLDER` with your own master password, then `docker compose up -d`.
2. `python -m venv venv`, activate it, `pip install -r requirements.txt` (`requirements-slm.txt` for the SLM experiment).
3. Copy `.env.example` to `.env` and add your own values. Variable names: `GROQ_API_KEY`, `OPEN_ROUTER_KEY`,
   `GoogleAIStudio_KEY`, `Requestify_KEY1`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `ODOO_URL`,
   `ODOO_DB`, `ODOO_ADMIN_USER`, `ODOO_ADMIN_PASSWORD`, `ODOO_API_KEY`, `ERP_CLIENT`, `LLM_TIMEOUT_SECONDS`.
4. Create the database with demo data and the read-only agent user:
   `python scripts/init_db.py`, then `python scripts/setup_readonly_user.py` (writes `ODOO_API_KEY` to `.env`).
5. Run the bench (each ticket: inject the fault, diagnose once, reset; resumable per ticket):

       python scripts/bench72.py --dry-run                         # what is left, no model call
       python scripts/bench72.py --resume --models gpt-oss-120b --sets h2 f1 f2a

   The runner refuses to start if any sealed file's hash changed. Results go to `eval/results/bench72/<model>/<set>/`.
   `python -m eval.bench72_summary` rebuilds `SUMMARY.md`, `STATE.json` and `RESUME.md`.

The agent only reads Odoo (`search`, `search_read`, `read`, `search_count`, `fields_get`, enforced in
`mcp_server/odoo_client.py`). The admin login is used only by the setup and fault-injection scripts. The fix
catalogue and approval/executor parts of the product are not part of this repository; every run here has
proposals switched off.

## Results

The results are the final snapshot of the development repository at commit bc43149, frozen on 2026-12-25 at 03:09 UTC.

| Folder | What |
|---|---|
| `eval/results/bench72/` | Per-ticket results of the 72-ticket bench (`<model>/<set>/<id>.json`, full trace in `<id>.full.json.gz`, failures in `<id>.infra.json`, per-model `settings.json` and `stop.json`), `notes.json` (every stop, retry and decision), `STATE.json`, `RESUME.md` and `SUMMARY.md` |
| `eval/results/hard/`, `eval/results/fresh/` | Earlier sealed runs on H2 and F1 (one JSONL row per ticket and run), reached-record analysis, trivial baselines |
| `eval/results/point2/` | Statistics of the earlier H2/F1 comparison (McNemar, splits) |
| `eval/results/classifiers/` | Classifier benchmark runs, predictions and paper tables |
| `eval/results/slm/`, `eval/results/slm_round2/` | Small-model experiment results |

`SUMMARY.md` gives, per model and set: n scored (and failed), correct, not sure, wrong-high, wrong-medium, safe,
the Wilson 95% interval for correct, fault vs healthy correct, median seconds, tokens and tool calls, and cost per
ticket in USD and PKR; then pooled results for complete models, exact McNemar tests against gpt-oss-120b (Groq),
the trivial baselines, and which models are incomplete and why. Infrastructure failures (quota, 429, 402, 403,
timeouts) are never scored and never counted as "not sure". This snapshot was taken while the cloud round was
still running; models marked incomplete in `SUMMARY.md` are incomplete in this snapshot.

## Limitations

See the Limitations section of the paper (small sealed sets, synthetic tickets on Odoo demo data, free-tier
quotas that left some models incomplete, keyword-based scoring).

## Citation

    @misc{tashkhees2026,
      title  = {Tashkhees: A Read-Only LLM Agent for Evidence-Grounded ERP Fault Diagnosis with Human Approval},
      author = {Muhammad Shayan Chughtai and Ameer Hamza},
      year   = {2026},
      note   = {UET Lahore, MS AI, Generative AI (AI-515). Citation details to be added.}
    }

## License

MIT (see `LICENSE`).
