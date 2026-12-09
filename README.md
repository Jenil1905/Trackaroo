# Trackaroo

Trackaroo turns Hindi, Hinglish and English dealership conversations into service requests. An advisor can read the original WhatsApp or SMS messages, review the requested booking, follow up on a safety complaint, and see the exact customer words behind a sales opportunity.

## Quick Start / Evaluator Guide

You need Git, Python 3 for the one-time credential setup, and a running Docker Engine or Docker Desktop with Compose v2. Port 8000 must be available. You can explore the landing page and the recorded cockpit queue without a model API key.

1. Clone the repository and create your local configuration.

   ```sh
   git clone https://github.com/Jenil1905/Trackaroo.git
   cd Trackaroo
   python3 demo/setup_env.py
   ```

   On Windows, use `py -3 demo/setup_env.py` if needed. On a fresh checkout, the setup script creates a repository-root `.env` with the default username `advisor` and a randomly generated password. Running setup again preserves the file. If you already have a partial `.env`, add the missing `ADVISOR_USERNAME` or `ADVISOR_PASSWORD` entry in your editor, using a password manager for a new password. Never commit or publish `.env` or its credentials.

2. Start the complete application from the repository root.

   ```sh
   docker compose up --build
   ```

   Leave this command running. Compose starts the private dealership mock automatically, waits for its health check, then starts the agent. Both services use named volumes. The mock needs no separate terminal or manual startup.

3. Open the [public landing page](http://localhost:8000/). It requires no login. Click **Open Desk** to open the [protected advisor cockpit](http://localhost:8000/app). Your browser displays its native HTTP Basic Authentication prompt.

   Open the repository-root `.env` in your local text editor. Use the **configured values** for both fields.

   | Browser field | Value to enter |
   |---|---|
   | Username | The value after `ADVISOR_USERNAME=`. Setup defaults to `advisor`. |
   | Password | The value after `ADVISOR_PASSWORD=`. Setup defaults to `advisor`. |

   After sign-in, the cockpit displays the request queue. Your browser may remember the credentials and skip the prompt on subsequent visits.

**Troubleshooting.** From the repository root in another terminal:

```sh
docker compose ps
docker compose logs --tail=40 agent mock-tools
curl -i http://localhost:8000/health
```

Both services should become healthy and the health endpoint should return HTTP 200. Stop with Ctrl+C in the foreground terminal or run `docker compose stop`. Both preserve the saved queue and mock state.

**If sign-in is rejected**, open `.env` privately in your editor and recheck both values. Keep the file, its contents and screenshots out of support messages. Shell variables with the same names override the file. After correcting the configuration, run `docker compose up -d` and try **Open Desk** in a fresh private browser window.

### Enable live extraction

Create a local `.env` for Compose, or export the variables in your shell. The evaluated configuration used `LLM_PROVIDER=groq` and `LLM_MODEL=openai/gpt-oss-20b`. Supply your own free-tier credential through `LLM_API_KEY`. Configure all three together and run `docker compose up -d` to apply changes. The application reads environment variables at startup; Compose performs the local file interpolation.

| Variable | Behaviour |
|---|---|
| `ADVISOR_USERNAME`, `ADVISOR_PASSWORD` | Shared HTTP Basic account. Both required for the cockpit, its assets, advisor API, docs and processing. A username must not contain a colon. Missing configuration fails closed with 401. |
| `AGENT_PORT` | Host loopback port for the agent, default 8000. |
| `MOCK_DB_PATH` | Compose stores the simulator snapshot at /data/inventory.sqlite3 in the dedicated mock-data volume. Direct mock runs without this setting are ephemeral. |
| `LLM_PROVIDER` | `groq` or `gemini`. Leave the provider, model and key unset for the offline preview. |
| `LLM_MODEL` | The Groq adapter accepts `openai/gpt-oss-20b` and `openai/gpt-oss-120b`. The Gemini adapter accepts `gemini-3.1-flash-lite`. Provider access depends on the account. |
| `LLM_API_KEY` | Private credential for the selected provider. Keep it in the environment or ignored local file. |
| `MOCK_TOOLS_URL` | Defaults to `http://mock-tools:8081` in Compose and `http://localhost:8081` for a host process. |
| `ADVISOR_IMPORT_HISTORY` | Defaults to `1`. Set to `0` before starting with a fresh database for an empty queue. Existing records persist. |
| `ADVISOR_DB_PATH` | Defaults to `var/advisor.sqlite3` for a host process. Compose sets `/data/advisor.sqlite3` inside its named volume. |

The mock service’s Compose settings specify a 15% injected failure rate and 1–3 second delays. Configure these through `FAILURE_RATE`, `MIN_DELAY_MS`, `MAX_DELAY_MS` and optional `SEED`. The agent reaches the mock over a private internal bridge. The mock publishes no host ports. Only the agent also joins the network used for provider egress.

## Architecture

```mermaid
flowchart LR
    Input[Conversation thread] --> API[FastAPI /process]
    API --> Engine[Extraction and workflow]
    Engine <-->|Structured JSON| Provider[Groq or Gemini]
    Engine <-->|Customer, slot, keyed ticket| Tools[Dealership mock]
    Tools --> Inventory[(SQLite inventory and receipts)]
    Engine --> Validate[Validate ticket]
    Validate --> DB[(SQLite)]
    Validate --> Response[Ticket response]
    Browser[Advisor cockpit] <-->|Read requests and update status| Advisor[Advisor API]
    Advisor <--> DB
```

- The extraction step reads the whole conversation and identifies the final request, vehicle clues, issue, urgency and mood. A separate check looks for attempts to override dealership rules.
- The workflow resolves customer identity, checks dates against the supplied thread clock, verifies service consent and requests the exact slot. It records booking success only on a confirmed tool receipt.
- Legal threats, unsafe vehicles, angry customers and uncertain cases appear in the advisor workflow. Sales enquiries about a vehicle, exchange, accessories or extended warranty carry evidence from customer messages.
- The SQLite store keeps one record per thread. Advisor handling status and booking-review state are separate from the processing result. The cockpit supports assignment to a shared follow-up queue, resolution and reopening.

The stack uses Python 3.12, FastAPI/Uvicorn, HTTPX, JSON Schema and SQLite. Both web pages use local HTML, CSS and JavaScript assets. Docker Compose runs the agent and the supplied dealership mock. [Design decisions](DECISIONS.md)

## Manual demo conversations

The curl examples use the generated username `advisor` and prompt for the password. Substitute your configured username if you changed it. Generate a fresh payload from a recorded thread for each new demo. The generator assigns a unique thread ID and sets the latest message and `now` to the same current instant. Earlier messages retain their spacing. It defaults to the local `TZ` setting or Asia/Kolkata and accepts `--timezone`.

```sh
python3 demo/manual_thread.py dev/labelled/threads/D001.json | curl -sS --user advisor http://localhost:8000/process -H 'Content-Type: application/json' --data-binary @-
```

You can substitute a local recording for the supplied development thread. Submitting a recording directly replays its supplied clock and original ID.

## API

| Method and path | Contract |
|---|---|
| `GET /health` | Returns `{"status":"ok"}`. |
| `POST /process` | Accepts one thread and returns one schema-validated ticket. Replays return the stored ticket, including its original usage. See the retry contract below. |
| `GET /api/advisor/summary` | Queue counts and dealership names. With `workspace=true`, includes the filtered list, matched count and selected detail in the same database snapshot. |
| `GET /api/advisor/requests` | Request summaries, newest message activity first. |
| `GET /api/advisor/requests/{id}` | Request details, chronological messages and sales evidence. Use the numeric advisor ID from the list. |
| `PATCH /api/advisor/requests/{id}` | Send an `action` and the current integer `version`. Actions are `new`, `in_progress`, `follow_up`, `resolved` and `review_booking`. Returns the updated detail, or the updated workspace when `workspace=true`. A stale version returns HTTP 409. |

Missing or incorrect credentials receive 401 with a Basic challenge. Private responses disable caching. Cross-site browser writes are refused with 403. API clients send HTTP Basic credentials in the authorization header. The examples prompt for the password.

A processing request includes `thread_id`, `dealership`, `now` and `messages`. Malformed JSON returns 400, an unsupported media type returns 415, and an invalid thread returns 422. Advisor edits return 404 for a missing request and 409 for a stale version. [Thread schema](schema/thread.schema.json) · [Ticket schema](schema/ticket.schema.json)

To submit a real development example to a local instance:

```sh
curl -sS --user advisor http://localhost:8000/process \
  -H 'Content-Type: application/json' \
  --data-binary @dev/labelled/threads/D001.json
```

An already imported thread replays its archived result. A new thread runs the workflow and can create a ticket or consume a slot.

### Thread identity and safe retries

One thread ID identifies one immutable submitted payload. The service computes SHA-256 over the entire validated JSON object with sorted object keys and compact separators. JSON formatting and object key order are immaterial. Array order, string content, timestamps (including their spelling), dealership and every message field are significant. IDs are case-sensitive. Unicode and punctuation are supported. Blank thread IDs and duplicate message IDs return a validation error.

| HTTP response | Meaning |
| --- | --- |
| 200, `X-Idempotent-Replay: false` | First confirmed result, including completion of a previously pending submission. |
| 200, `X-Idempotent-Replay: true` | Completed earlier. Returns the original ticket and usage without calling a provider or dealership tool or changing advisor state. |
| 409 | The ID already belongs to different content, including an in-flight submission. The original is protected. |
| 409 with `detail.code` = `legacy_ticket_unconfirmed` | The identical historical request has no saved ticket receipt. Reconcile it with dealership records before taking further action. Resending cannot resolve this condition. |
| 503 with `Retry-After` | Another worker is still busy or the ticket receipt is uncertain. Resend the identical original payload after the indicated delay. |
| 400 / 415 / 422 | Malformed JSON / unsupported media type / invalid thread or message. A 422 identifies the offending field or rule. |

After a timeout, keep the original thread ID, `now` and messages for every retry. Give a genuinely new conversation its own ID. If the first worker loses a ticket receipt, an identical retry resumes its saved booking decision using the same mock idempotency key. After completion, retries return the saved result even after an agent restart. `X-LLM-Usage` describes the original extraction (`complete` or `partial`), or `unknown` for older records without saved metering status.

The legacy HTTP workflow attempted a ticket for every stored advisor request, including those whose booking status was `not_needed`. A null ticket ID in these rows leaves creation unconfirmed. Extraction-only output and pending plans can legitimately have a null ID. The mock offers no permitted read-only receipt lookup, and its create endpoint can write when a key is absent. The reconciliation response preserves the advisor record and makes no model or tool calls.

Workers on the same host must share the SQLite database and its adjacent lock directory on a local filesystem supporting POSIX file locks (as in Docker Compose). The migration preserves existing rows, using the payload currently on disk as their identity.

## Tests and evaluation

For host development, use Python 3.12 with venv support:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r agent/requirements-test.txt -r mock-tools/requirements.txt -r eval/requirements.txt
python -m pytest -q agent/tests mock-tools/tests
```

The suite uses disposable databases, generated advisor credentials and mocked model responses. Additional checks from the repository root:

```sh
node agent/tests/cockpit_browser.mjs
python agent/tests/check_compose_boundary.py
docker compose -p trackaroo-check build
python agent/tests/check_duplicate_workers.py trackaroo-check-agent trackaroo-check-mock-tools
AGENT_IMAGE=trackaroo-check-agent python agent/tests/check_container_restart.py
```

The browser check requires Node 22+ and Chrome (set `CHROME_BIN` if needed). To regenerate the public gallery, add `--capture-previews` to the browser command. It creates an isolated fictional queue with no phone numbers.

For host-only development, run the following in separate terminals from the repo root, using the same activated Python environment. Create the data directory first with `mkdir -p var`. Export advisor credentials in the agent terminal and configure provider variables there for live inference.

```sh
MOCK_DB_PATH="$PWD/var/inventory.sqlite3" python -m uvicorn app:app --app-dir mock-tools --host 127.0.0.1 --port 8081
MOCK_TOOLS_URL=http://127.0.0.1:8081 python -m uvicorn agent.api:app --host 127.0.0.1 --port 8000
```

| Official development metric | 60 labelled threads |
|---|---:|
| Intent macro F1 | 0.861184 |
| Abstention-adjusted field accuracy | 76.29% |
| Escalation recall | 88.89% (8/9) |
| Average model calls | 1.00 |
| Average tokens | 1,600.38 |
| Booking accuracy | 75.00% (45/60) |

All 60 responses passed schema validation. The archived mock audit recorded zero duplicate tickets and zero forbidden bookings. Endpoint latency was 6.397 s at p50 and 11.462 s at p95. These measurements apply to the labelled development set. The reproducible score replay uses the saved predictions and requires no inference. [Exact results](results.json) · [Official evaluation and replay](ai-logs/07-official-evaluation.md) · [Captured predictions](ai-logs/06-live-predictions.jsonl)

For a **fresh live evaluation**, use a disposable mock and a fresh advisor database with `ADVISOR_IMPORT_HISTORY=0` so labelled threads actually run inference. Use the host-only setup above with new database paths for both processes. The supplied runner resets the specified mock. Give Python Requests a private mode-0600 netrc file through the `NETRC` environment variable with a `machine localhost` entry for the agent. Use `127.0.0.1` for the disposable mock so its requests do not match the agent credential entry. The Compose mock is accessible only within its bridge.

```sh
python eval/run_dev.py --agent http://localhost:8000/process --tools http://127.0.0.1:8081 --threads dev/labelled/threads --out eval/outputs
python eval/score.py --outputs eval/outputs --labels dev/labelled/labels --tools http://127.0.0.1:8081 --json
```

## Deployment and recovery

Run Compose on a single host with local persistent volumes. Terminate HTTPS at a trusted reverse proxy and forward to 127.0.0.1:8000, preserving the Authorization header. Keep credentials in a secret manager or mode-0600 local environment file. Disable authorization-header logging at the proxy. The browser manages the Basic challenge. Use HTTPS for all remote access. The shared account has no per-advisor attribution or independent logout. Access to Docker or the host grants privileged access to both services.

Back up advisor-data and mock-data together with both writers stopped. A mock transaction includes the slot decrement, ticket and keyed receipt. A lost response can be replayed after either service restarts when both volumes survive. The simulator serializes its small inventory and ticket list per write. This design targets a single dealership demo. Before upgrading an older **in-memory** mock with bookings, drain the agent, preserve its database and export the old mock's ticket ledger while it is still running. For the original Compose installation, stop the old agent first. Save the running old mock’s `GET /admin/tickets` response to a private mode-0600 file outside Git and verify its count against the source. With the updated image built and the agent still stopped, run `docker compose run --rm --no-deps -T mock-tools python app.py --restore-ledger < /private/path/ledger.json`. The importer verifies contiguous IDs, capacity and unique keys in one transaction and refuses to overwrite an occupied ledger. Check preserved counts and pending submissions before starting the agent. Use the original slot fixtures. If the old mock was already lost or reset, reconcile with dealership records before processing retries. An empty new volume cannot reconstruct an old receipt. The archived cockpit import also does not recreate mock bookings.

The workflow needs affirmative, customer-authored service consent, an identified vehicle and one reconciled available slot. A question about availability, unresolved alternatives or a conflicting date stays pending. Language interpretation and vehicle selection still have errors. The original benchmark above remains archived. See the [fresh comparison and booking diagnostics](ai-logs/16-hardening.md).

## AI workflow evidence

The milestone logs record prompts, implementation decisions, failed checks and measured outcomes. [Selected public Codex session messages](ai-logs/16-codex-excerpts.md) preserve actual user and assistant text with local paths removed. These excerpts supplement the logs. A complete native Markdown export requires an idle interactive Codex session. From the TUI use `/export` to a private file, then redact sensitive turns before sharing. [Codex command reference](https://developers.openai.com/codex/cli/slash-commands)
