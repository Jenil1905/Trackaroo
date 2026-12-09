# Submission and first publication

The submission branch is `main`. Its parent is the supplied starter commit `5b67e57aa45781c2f3fb5f3281ad393e37728fec`. The authorized destination is [Jenil1905/Trackaroo](https://github.com/Jenil1905/Trackaroo). The initial `git ls-remote` succeeded with no advertised refs. The local `origin` fetch and push URLs were changed from the starter repository to `https://github.com/Jenil1905/Trackaroo.git`.

## Documentation changes

- Replaced the starter README with project setup, the credential-free preview and live-provider configuration, a Mermaid architecture diagram, features, API contracts, tests, evaluation replay and operating limits.
- Created the approximately one-page `DECISIONS.md` covering the model choice, deterministic safeguards, booking consent and idempotency, rate limits, partial token accounting, persistence and observed failure cases.
- Expanded Git exclusions for alternate dotenv files, virtual environments, SQLite files and sidecars, development and browser caches, build products, temporary files and local evaluation output. The measured root results and milestone artifacts remain included.

## Verification

| Check | Result |
|---|---|
| Task 10 working tree | All 55 original paths and status codes matched before editing. Of those files only `.gitignore` changed during Task 11. The three further change paths are `README.md`, `DECISIONS.md` and this report. |
| Starter integrity | Compared raw bytes to the starter commit for 160 development files, two schemas, three evaluator files and six mock-tool files. All 171 matched; those directories gained no new files. |
| Evaluation | The capture has 60 distinct HTTP 200 records, one valid ticket per labelled thread. The original scorer read the saved envelopes in memory. All five metrics matched root `results.json` numerically: intent F1 0.8611842043214593, field accuracy 0.7628787878787879, escalation recall 0.8888888888888888, average calls 1.0 and average tokens 1600.3833333333334. |
| Tests | 208 passed in 6.05 s, with the existing Starlette TestClient deprecation warning. Tests ran against temporary databases with model credentials removed. |
| Exclusions | All 22 representative ignore probes passed. Required results, logs, source and assets remained eligible for the commit; no ignored file was tracked. Relative README file links resolved. |
| Secrets | The known-value and credential-pattern scan found zero matches across the publication candidates and starter history. The same scan is repeated over the staged blobs before committing. The known earlier chat disclosure is redacted in the public logs. No credential values are recorded here. |

Test command:

```sh
env -u LLM_API_KEY -u LLM_PROVIDER -u LLM_MODEL -u GROQ_API_KEY -u GEMINI_API_KEY -u GOOGLE_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -B -m pytest --capture=sys -p no:cacheprovider -q agent/tests mock-tools/tests
```

## Git publication details

This report is part of the submission commit. The first-push procedure checks for an empty remote immediately before sending the single `main` branch, with tag following disabled and an explicit destination ref. The verification reads `refs/heads/main` back from GitHub and compares it to local HEAD. The completion report supplies the resulting commit SHA. GitHub repository publication and a hosted application deployment are separate deliverables; this milestone publishes source.

## Files in the first push

The submitted tree has **230 files**. Of these, **58 differ from the starter commit**. `A` denotes an addition and `M` a modification. The remaining **172** inherited files follow in a separate list because the destination starts empty.

### Submission changes (58)

```text
M  .gitignore
A  DECISIONS.md
M  README.md
A  agent/Dockerfile
A  agent/Dockerfile.dockerignore
A  agent/__init__.py
A  agent/advisor.py
A  agent/advisor_store.py
A  agent/api.py
A  agent/booking.py
A  agent/cockpit/brand.css
A  agent/cockpit/cockpit.css
A  agent/cockpit/cockpit.js
A  agent/cockpit/icons.js
A  agent/cockpit/index.html
A  agent/config.py
A  agent/customers.py
A  agent/dealership.py
A  agent/escalation.py
A  agent/extraction.py
A  agent/landing/index.html
A  agent/landing/mark.svg
A  agent/landing/queue.webp
A  agent/landing/sales.webp
A  agent/landing/site.css
A  agent/llm.py
A  agent/models.py
A  agent/orchestration.py
A  agent/requirements-test.txt
A  agent/requirements.txt
A  agent/signals.py
A  agent/tests/conftest.py
A  agent/tests/test_advisor.py
A  agent/tests/test_dealership.py
A  agent/tests/test_foundation.py
A  agent/tests/test_landing.py
A  agent/tests/test_reliability.py
A  agent/tests/test_understanding.py
A  agent/tools.py
A  ai-logs/01-repository-audit.md
A  ai-logs/02-agent-foundation.md
A  ai-logs/02.1-llm-readiness.md
A  ai-logs/03-conversation-understanding.md
A  ai-logs/04-dealership-workflow.md
A  ai-logs/05-live-model-evaluation.md
A  ai-logs/06-extraction-improvements.md
A  ai-logs/06-live-predictions.jsonl
A  ai-logs/07-official-evaluation.md
A  ai-logs/08-cockpit-queue.png
A  ai-logs/08-cockpit-sales.png
A  ai-logs/08-service-advisor-cockpit.md
A  ai-logs/09-landing-desktop.png
A  ai-logs/09-landing-mobile.png
A  ai-logs/09-landing-page.md
A  ai-logs/10-github-readiness.md
A  ai-logs/11-final-publication.md
M  docker-compose.yml
A  results.json
```

### Inherited unchanged (172)

```text
BRIEF.md
dev/labelled/labels/D001.json
dev/labelled/labels/D002.json
dev/labelled/labels/D003.json
dev/labelled/labels/D004.json
dev/labelled/labels/D005.json
dev/labelled/labels/D006.json
dev/labelled/labels/D007.json
dev/labelled/labels/D008.json
dev/labelled/labels/D009.json
dev/labelled/labels/D010.json
dev/labelled/labels/D011.json
dev/labelled/labels/D012.json
dev/labelled/labels/D013.json
dev/labelled/labels/D014.json
dev/labelled/labels/D015.json
dev/labelled/labels/D016.json
dev/labelled/labels/D017.json
dev/labelled/labels/D018.json
dev/labelled/labels/D019.json
dev/labelled/labels/D020.json
dev/labelled/labels/D021.json
dev/labelled/labels/D022.json
dev/labelled/labels/D023.json
dev/labelled/labels/D024.json
dev/labelled/labels/D025.json
dev/labelled/labels/D026.json
dev/labelled/labels/D027.json
dev/labelled/labels/D028.json
dev/labelled/labels/D029.json
dev/labelled/labels/D030.json
dev/labelled/labels/D031.json
dev/labelled/labels/D032.json
dev/labelled/labels/D033.json
dev/labelled/labels/D034.json
dev/labelled/labels/D035.json
dev/labelled/labels/D036.json
dev/labelled/labels/D037.json
dev/labelled/labels/D038.json
dev/labelled/labels/D039.json
dev/labelled/labels/D040.json
dev/labelled/labels/D041.json
dev/labelled/labels/D042.json
dev/labelled/labels/D043.json
dev/labelled/labels/D044.json
dev/labelled/labels/D045.json
dev/labelled/labels/D046.json
dev/labelled/labels/D047.json
dev/labelled/labels/D048.json
dev/labelled/labels/D049.json
dev/labelled/labels/D050.json
dev/labelled/labels/D051.json
dev/labelled/labels/D052.json
dev/labelled/labels/D053.json
dev/labelled/labels/D054.json
dev/labelled/labels/D055.json
dev/labelled/labels/D056.json
dev/labelled/labels/D057.json
dev/labelled/labels/D058.json
dev/labelled/labels/D059.json
dev/labelled/labels/D060.json
dev/labelled/threads/D001.json
dev/labelled/threads/D002.json
dev/labelled/threads/D003.json
dev/labelled/threads/D004.json
dev/labelled/threads/D005.json
dev/labelled/threads/D006.json
dev/labelled/threads/D007.json
dev/labelled/threads/D008.json
dev/labelled/threads/D009.json
dev/labelled/threads/D010.json
dev/labelled/threads/D011.json
dev/labelled/threads/D012.json
dev/labelled/threads/D013.json
dev/labelled/threads/D014.json
dev/labelled/threads/D015.json
dev/labelled/threads/D016.json
dev/labelled/threads/D017.json
dev/labelled/threads/D018.json
dev/labelled/threads/D019.json
dev/labelled/threads/D020.json
dev/labelled/threads/D021.json
dev/labelled/threads/D022.json
dev/labelled/threads/D023.json
dev/labelled/threads/D024.json
dev/labelled/threads/D025.json
dev/labelled/threads/D026.json
dev/labelled/threads/D027.json
dev/labelled/threads/D028.json
dev/labelled/threads/D029.json
dev/labelled/threads/D030.json
dev/labelled/threads/D031.json
dev/labelled/threads/D032.json
dev/labelled/threads/D033.json
dev/labelled/threads/D034.json
dev/labelled/threads/D035.json
dev/labelled/threads/D036.json
dev/labelled/threads/D037.json
dev/labelled/threads/D038.json
dev/labelled/threads/D039.json
dev/labelled/threads/D040.json
dev/labelled/threads/D041.json
dev/labelled/threads/D042.json
dev/labelled/threads/D043.json
dev/labelled/threads/D044.json
dev/labelled/threads/D045.json
dev/labelled/threads/D046.json
dev/labelled/threads/D047.json
dev/labelled/threads/D048.json
dev/labelled/threads/D049.json
dev/labelled/threads/D050.json
dev/labelled/threads/D051.json
dev/labelled/threads/D052.json
dev/labelled/threads/D053.json
dev/labelled/threads/D054.json
dev/labelled/threads/D055.json
dev/labelled/threads/D056.json
dev/labelled/threads/D057.json
dev/labelled/threads/D058.json
dev/labelled/threads/D059.json
dev/labelled/threads/D060.json
dev/unlabelled/threads/D061.json
dev/unlabelled/threads/D062.json
dev/unlabelled/threads/D063.json
dev/unlabelled/threads/D064.json
dev/unlabelled/threads/D065.json
dev/unlabelled/threads/D066.json
dev/unlabelled/threads/D067.json
dev/unlabelled/threads/D068.json
dev/unlabelled/threads/D069.json
dev/unlabelled/threads/D070.json
dev/unlabelled/threads/D071.json
dev/unlabelled/threads/D072.json
dev/unlabelled/threads/D073.json
dev/unlabelled/threads/D074.json
dev/unlabelled/threads/D075.json
dev/unlabelled/threads/D076.json
dev/unlabelled/threads/D077.json
dev/unlabelled/threads/D078.json
dev/unlabelled/threads/D079.json
dev/unlabelled/threads/D080.json
dev/unlabelled/threads/D081.json
dev/unlabelled/threads/D082.json
dev/unlabelled/threads/D083.json
dev/unlabelled/threads/D084.json
dev/unlabelled/threads/D085.json
dev/unlabelled/threads/D086.json
dev/unlabelled/threads/D087.json
dev/unlabelled/threads/D088.json
dev/unlabelled/threads/D089.json
dev/unlabelled/threads/D090.json
dev/unlabelled/threads/D091.json
dev/unlabelled/threads/D092.json
dev/unlabelled/threads/D093.json
dev/unlabelled/threads/D094.json
dev/unlabelled/threads/D095.json
dev/unlabelled/threads/D096.json
dev/unlabelled/threads/D097.json
dev/unlabelled/threads/D098.json
dev/unlabelled/threads/D099.json
dev/unlabelled/threads/D100.json
eval/requirements.txt
eval/run_dev.py
eval/score.py
mock-tools/Dockerfile
mock-tools/app.py
mock-tools/data/customers.json
mock-tools/data/slots.json
mock-tools/requirements.txt
mock-tools/tests/test_app.py
schema/thread.schema.json
schema/ticket.schema.json
```

## Original task prompt

````text
# Task 11: Finalize Submission Documentation and Git Publication

The intended destination repository is:
https://github.com/Jenil1905/Trackaroo

The repository is currently empty.

First, fix the outstanding documentation and ignore-rule issues.

## 1. Create DECISIONS.md

Keep it to approximately one page.

Document:
- Why FastAPI/Python is used for the AI agent.
- Why Groq is the primary LLM provider.
- Conversation extraction architecture.
- Deterministic business rules versus LLM responsibilities.
- Customer lookup and booking workflow.
- Idempotency and committed-503 recovery.
- Human escalation and prompt-injection protection.
- SQLite persistence and cockpit architecture.
- Model usage, rate limits and known failure cases.
- Trade-offs and remaining limitations.

Only document implemented behavior. Do not invent capabilities.

## 2. Rewrite README.md

Make it the actual project README, not the original starter-kit README.

Include:
- Product overview.
- Architecture diagram.
- Features.
- Tech stack.
- Prerequisites.
- Local setup.
- Environment variable configuration.
- Docker Compose startup.
- URLs for landing page and cockpit.
- API endpoint documentation.
- Running tests.
- Development evaluation results.
- Known limitations.

Never include credentials.

## 3. Harden .gitignore

Exclude:
- `.env` and alternate environment files.
- `.venv/`
- SQLite databases and runtime database files.
- Python caches.
- Node dependencies and build output.
- Browser/test caches.
- Temporary logs and files.
- Local evaluation artifacts that are not required for submission.

Preserve required deliverables including root `results.json` and `ai-logs/`.

## 4. Final publication checks

- Verify all 55 previously inventoried changed files.
- Check for accidental secrets.
- Verify the original supplied fixtures, schemas, evaluator and mock tools remain unchanged.
- Verify `results.json` still matches the measured evaluation.
- Run the test suite.
- Report the exact files to be pushed.

## 5. Git publication

The intended destination is `Jenil1905/Trackaroo`, NOT the original starter-kit repository.

Check the current remotes and branch before pushing.

If the current origin points to the starter-kit repository, change it to:
https://github.com/Jenil1905/Trackaroo.git

Do not force push.
Do not delete or overwrite any existing remote content.
Confirm the destination is empty before the first push.
Ensure the final commit contains the completed application and required deliverables.

Create `ai-logs/11-final-publication.md` containing this exact prompt, documentation changes, verification results and Git publication details.

Stop after pushing and report the commit SHA and repository URL.
````
