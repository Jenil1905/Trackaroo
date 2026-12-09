# GitHub publication readiness

**Submission is incomplete.** The required root `DECISIONS.md` is missing, and the README still tells readers to add the agent. The five development metrics reproduce exactly. No credential was detected in the publication set. A Groq key was shared earlier in the conversation and should be revoked or rotated if still active. Its value is omitted here.

## Git and publication destination

- Repository root: `Trackaroo_Starter_Kit/`. Branch: `main`. HEAD: `5b67e57aa45781c2f3fb5f3281ad393e37728fec` (starter kit).
- The index is empty of changes. HEAD is zero ahead and zero behind the local `origin/main` reference; remote freshness, visibility and write permission were not checked. The existing push destination is `github.com/PratyushMishra-2nd/Trackaroo_Starter_Kit`. Confirm the intended submission destination before publishing.
- Before this report there were 2 modified tracked files and 52 untracked files. Including the report, staging all current non-ignored changes would include **55 paths: 2 modified and 53 new**. A commit using the current index would contain no changes.
- The audit performed no staging, commit, fetch, push, remote creation, mock reset or live inference. This log is the only project file written.

## Deliverables and submission gaps

| Deliverable | Finding |
|---|---|
| Agent and Compose | Present. The FastAPI application implements `POST /process` and `GET /health`; Compose defines the agent and existing mock service. |
| Cockpit and landing page | Source, packaged assets and routes are present at `/app` and `/`. Task 09 documents local verification. A public deployment at the required common URL was not established by this audit. |
| Evaluation | Root `results.json`, 60 saved prediction envelopes and the official scorer are present. Project-authored tests exercise the endpoint, provider errors and dealership workflows. The live-run procedure and score replay are documented in milestone logs. The runnable scripts under `eval/` are the original starter scripts; no separate standalone project-authored live-evaluation command was found. The brief asks for an own test harness. |
| Decisions | **Missing.** The brief requires a root `DECISIONS.md` of at most one page covering models and rationale, rate limits, approaches tried and dropped, and remaining failure cases. |
| AI logs | `ai-logs/` contains milestone prompts, reports, predictions and screenshots. The brief specifically asks for exported AI sessions. The markdown files document the work; no separate native session export was identified. Any export would need credential redaction, including the earlier pasted key. |
| README | Present and free of detected secrets. It names `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` and `MOCK_TOOLS_URL`, explains mock timing controls and gives evaluator commands. Its quick start launches only the mock and asks users to start/add the agent themselves. It lacks the implemented provider/model examples, credential-free local preview, UI URLs in the quick start, and `ADVISOR_DB_PATH` / `ADVISOR_IMPORT_HISTORY` settings. A reproducible handoff needs the actual two-service startup command and safe environment examples. |

## Security and exclusions

- Checked the 175 tracked worktree files, all 52 initially untracked files, the index blobs and all locally reachable commits (one). Checked this report separately after writing it. The scan covered the exact locally configured secret, common provider tokens, private-key markers, literal secret assignments, bearer tokens, JWTs and credentials embedded in URLs. Only detection categories and paths were eligible for output. There were no matches. This is a pattern and known-value scan; it cannot certify the absence of every possible credential.
- The existing `.env` is mode 0600, ignored and absent from the index and reachable history. Its configured secret did not match publication candidates. The Task 04 log redacts the key from its recorded prompt. The agent build uses a default-deny Docker context with selected file allowlists. All six raster assets decode; the two landing WebPs also match the cockpit screenshot pixels.
- Git currently excludes `.env`, `.venv/`, `__pycache__/`, `*.pyc`, `node_modules/`, `eval/outputs/` and `/var/` (including the default local SQLite file and its WAL/SHM sidecars). Compose stores its database in a named volume. The actual ignored inventory, collapsed by directory, was `.env` and `.venv/`. No ignored files were already tracked.
- Ignore coverage is **partial** for alternative locations and names. Probes such as `.env.local`, `.env.backup`, `.pytest_cache/test`, `.ruff_cache/test`, `.mypy_cache/test`, `advisor.sqlite3`, `agent/local.db`, `scratch.tmp` and `sample.log` matched no ignore rule. None appears in the commit inventory. Overrides that place runtime files outside `var/` need particular care.
- **Before public hosting:** Compose publishes mock port 8081. The mock exposes unauthenticated administrative reads and reset. The advisor API permits access to conversations and workflow updates, and a configured `/process` can consume provider quota. The cockpit was built for trusted-network use. Keep the mock/admin service private and establish access controls for customer data, mutations and paid-by-quota processing before exposing a real dealership deployment. The repository already includes customer-like names, contact details and conversations from the supplied development dataset; the preview screenshots use that data.

## Evaluation integrity

1. Compared every tracked file under `dev/` (160), `schema/` (2), `eval/` (3) and `mock-tools/` (6) directly with its HEAD blob. All **171 files were byte-identical**. There were no additions, staged changes or deletions in these paths. No individual development thread IDs or gold-label paths appeared in the production Python/JavaScript sources. The historical cockpit importer reads original conversations and saved predictions.
2. Verified the 60 distinct prediction IDs exactly cover the original labelled threads and labels. All 60 HTTP responses were successful, free of recorded request errors and valid against the supplied ticket schema. The tickets, HTTP statuses and latencies also matched the original isolated run’s host-side capture. Its final audit recorded 60 tickets, one per thread.
3. Ran the unmodified `eval.score.score` calculation with the saved envelopes supplied in memory and labels read from disk. The five numeric results matched `results.json` exactly. These five metrics use prediction records and require no running tool server.

| Development metric | Recomputed |
|---|---:|
| Intent macro F1 | 0.8611842043214593 |
| Field accuracy | 0.7628787878787879 |
| Escalation recall | 0.8888888888888888 |
| Average calls | 1.0 |
| Average tokens | 1600.3833333333334 |

SHA-256: `results.json` = `740e37e8df59959e64c0e52168a16087fdd12082152a9d3038ab9944df5643d8`; predictions = `012ecfed3004f5704be02a2f4e7120552234cfaf2384827e879d177003368e8a`; scorer = `c7913133d2e46aba5e82974d88cc8ddbcc5c95a4bd0ae511ad380826137d8550`. The results file is new to Git. The evidence for it comes from the captured outputs and independent recomputation.

## Exact pending file inventory

The following is the working tree relative to HEAD, including this report. ` M` denotes an unstaged modification and `??` an untracked file. The 36 new agent paths comprise backend code, static assets, container packaging, dependencies and tests. The remaining additions are milestone artifacts and the measured results. No file is staged.

```text
 M .gitignore
 M docker-compose.yml
?? agent/Dockerfile
?? agent/Dockerfile.dockerignore
?? agent/__init__.py
?? agent/advisor.py
?? agent/advisor_store.py
?? agent/api.py
?? agent/booking.py
?? agent/cockpit/brand.css
?? agent/cockpit/cockpit.css
?? agent/cockpit/cockpit.js
?? agent/cockpit/icons.js
?? agent/cockpit/index.html
?? agent/config.py
?? agent/customers.py
?? agent/dealership.py
?? agent/escalation.py
?? agent/extraction.py
?? agent/landing/index.html
?? agent/landing/mark.svg
?? agent/landing/queue.webp
?? agent/landing/sales.webp
?? agent/landing/site.css
?? agent/llm.py
?? agent/models.py
?? agent/orchestration.py
?? agent/requirements-test.txt
?? agent/requirements.txt
?? agent/signals.py
?? agent/tests/conftest.py
?? agent/tests/test_advisor.py
?? agent/tests/test_dealership.py
?? agent/tests/test_foundation.py
?? agent/tests/test_landing.py
?? agent/tests/test_reliability.py
?? agent/tests/test_understanding.py
?? agent/tools.py
?? ai-logs/01-repository-audit.md
?? ai-logs/02-agent-foundation.md
?? ai-logs/02.1-llm-readiness.md
?? ai-logs/03-conversation-understanding.md
?? ai-logs/04-dealership-workflow.md
?? ai-logs/05-live-model-evaluation.md
?? ai-logs/06-extraction-improvements.md
?? ai-logs/06-live-predictions.jsonl
?? ai-logs/07-official-evaluation.md
?? ai-logs/08-cockpit-queue.png
?? ai-logs/08-cockpit-sales.png
?? ai-logs/08-service-advisor-cockpit.md
?? ai-logs/09-landing-desktop.png
?? ai-logs/09-landing-mobile.png
?? ai-logs/09-landing-page.md
?? ai-logs/10-github-readiness.md
?? results.json
```

## Original task prompt

````text
# Task 10: GitHub Publication Readiness

Inspect the entire repository before publishing.

Do not push or commit anything yet.

1. Check git status and current branch.
2. Review all changed and untracked files.
3. Verify `.env`, API keys, `.venv`, caches, SQLite runtime databases and temporary files are excluded.
4. Scan tracked files and pending changes for secrets.
5. Verify required deliverables exist:
   - Agent implementation
   - Cockpit
   - Landing page
   - results.json
   - DECISIONS.md
   - ai-logs/
   - Docker Compose configuration
6. Check that no evaluation fixtures or results were manipulated.
7. Verify the README contains setup instructions and environment variable documentation without secrets.
8. Report the exact files that would be committed.
9. Report any security or submission blockers.

Do not modify files, commit, create a remote repository or push.

Create `ai-logs/10-github-readiness.md` with findings and this exact prompt.
````
