# Trackaroo

Trackaroo turns Hindi, Hinglish and English dealership conversations into service requests. An advisor can read the original WhatsApp or SMS messages, review the requested booking, follow up on a safety complaint, and see the exact customer words behind a sales opportunity.

## Run locally

Install Docker Engine or Docker Desktop with the Compose v2 plugin. Run these commands from the repository root. Ports 8000 and 8081 must be available. A local Python installation is only needed for tests, the evaluator or running the agent outside Docker.

```sh
docker compose up --build
```

With the three `LLM_*` variables unset, the website and cockpit work without credentials. On first startup the cockpit imports the 60 previously processed development conversations. New submissions in this mode take the human-review path. The Compose named volume `advisor-data` keeps advisor work across restarts.

| Local URL | Purpose |
|---|---|
| [Product page](http://localhost:8000/) | Features, workflow and screenshots of the actual cockpit |
| [Service Desk](http://localhost:8000/app) | Request queue, conversation details, bookings and sales evidence |
| [Interactive API](http://localhost:8000/docs) | FastAPI route documentation |
| [Agent health](http://localhost:8000/health) | Agent health endpoint |
| [Mock health](http://localhost:8081/health) | Dealership simulator |

### Enable live extraction

Create a local `.env` for Compose, or export the variables in your shell. The evaluated configuration used `LLM_PROVIDER=groq` and `LLM_MODEL=openai/gpt-oss-20b`. Supply your own free-tier credential through `LLM_API_KEY`. Configure all three together and run `docker compose up -d` to apply changes. The application reads environment variables at startup; Compose performs the local file interpolation.

| Variable | Behaviour |
|---|---|
| `LLM_PROVIDER` | `groq` or `gemini`. Leave the provider, model and key unset for the offline preview. |
| `LLM_MODEL` | The Groq adapter accepts `openai/gpt-oss-20b` and `openai/gpt-oss-120b`. The Gemini adapter accepts `gemini-3.1-flash-lite`. Provider access depends on the account. |
| `LLM_API_KEY` | Private credential for the selected provider. Keep it in the environment or ignored local file. |
| `MOCK_TOOLS_URL` | Defaults to `http://mock-tools:8081` in Compose and `http://localhost:8081` for a host process. |
| `ADVISOR_IMPORT_HISTORY` | Defaults to `1`. Set to `0` before starting with a fresh database for an empty queue. Existing records persist. |
| `ADVISOR_DB_PATH` | Defaults to `var/advisor.sqlite3` for a host process. Compose sets `/data/advisor.sqlite3` inside its named volume. |

The mock service’s Compose settings specify a 15% injected failure rate and 1–3 second delays. Its own environment also supports `SEED` for reproducible failures.

## Architecture

```mermaid
flowchart LR
    Input[Conversation thread] --> API[FastAPI /process]
    API --> Engine[Extraction and workflow]
    Engine <-->|Structured JSON| Provider[Groq or Gemini]
    Engine <-->|Customer, slot, keyed ticket| Tools[Dealership mock]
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

Generate a fresh payload from a recorded thread for each new demo. The generator assigns a unique thread ID and sets the latest message and `now` to the same current instant. Earlier messages retain their spacing. It defaults to the local `TZ` setting or Asia/Kolkata and accepts `--timezone`.

```sh
python3 demo/manual_thread.py dev/labelled/threads/D001.json | curl -sS http://localhost:8000/process -H 'Content-Type: application/json' --data-binary @-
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

A processing request includes `thread_id`, `dealership`, `now` and `messages`. Malformed JSON returns 400, an unsupported media type returns 415, and an invalid thread returns 422. Advisor edits return 404 for a missing request and 409 for a stale version. [Thread schema](schema/thread.schema.json) · [Ticket schema](schema/ticket.schema.json)

To submit a real development example to a local instance:

```sh
curl -sS http://localhost:8000/process \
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

The tests use mocked model responses and isolated databases. To serve the app from this environment, start the mock with `docker compose up -d mock-tools` and run `python -m uvicorn agent.api:app --host 127.0.0.1 --port 8000` from the project root. Set any live provider variables in that process’s environment.

| Official development metric | 60 labelled threads |
|---|---:|
| Intent macro F1 | 0.861184 |
| Abstention-adjusted field accuracy | 76.29% |
| Escalation recall | 88.89% (8/9) |
| Average model calls | 1.00 |
| Average tokens | 1,600.38 |
| Booking accuracy | 75.00% (45/60) |

All 60 responses passed schema validation. The archived mock audit recorded zero duplicate tickets and zero forbidden bookings. Endpoint latency was 6.397 s at p50 and 11.462 s at p95. These measurements apply to the labelled development set. The reproducible score replay uses the saved predictions and requires no inference. [Exact results](results.json) · [Official evaluation and replay](ai-logs/07-official-evaluation.md) · [Captured predictions](ai-logs/06-live-predictions.jsonl)

For a **fresh live evaluation**, use a disposable mock and a fresh advisor database with `ADVISOR_IMPORT_HISTORY=0` so labelled threads actually run inference. The supplied runner resets the specified mock and submits the threads to the agent:

```sh
python eval/run_dev.py --agent http://localhost:8000/process --tools http://localhost:8081 --threads dev/labelled/threads --out eval/outputs
python eval/score.py --outputs eval/outputs --labels dev/labelled/labels --tools http://localhost:8081 --json
```

## Operating limits

The cockpit assumes a trusted dealership network and has a shared advisor queue. Restrict access to customer conversations, workflow mutations and processing before a real deployment, and keep the mock administration port private. The mock holds its own tickets and inventory in memory; historical cockpit imports do not recreate those bookings. Groq’s development run still missed some non-booking deadlines, pickup requests and a split-sentence buying enquiry. The public landing page uses recorded screenshots, and local verification does not establish a hosted service URL.
