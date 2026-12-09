# Trackaroo starter kit repository audit

Audited starter revision `5b67e57` on `main`. Paths below are relative to the Git root, `Trackaroo_Starter_Kit/`, one level below the supplied workspace directory. This is a source and fixture audit. No dependencies were installed, services started, tests run or metrics claimed.

## Important findings

- The only running application supplied is the mock dealership service. The schemas, test fixtures and scorer provide a usable contract for building an agent. The submitted product also needs a cockpit, a landing page and a reproducible evaluation.
- Every thread needs exactly one server ticket, including cancellations, complaints, spam and abstentions. Only a customer-authorized slot may consume capacity. A failed HTTP response can mean the booking already committed.
- The dev set contains a reproducible conflict. D052 and D055 both expect `S0118E`. The fixture gives it capacity 3 with 2 already booked. The runner resets once, so only one of those threads can truthfully return the expected booking in a normal run. With sorted input and successful tool calls, D052 gets the place and D055 should produce an open ticket and `awaiting_customer`. Report the mismatch.
- The local scorer measures eleven extracted fields, intent and other diagnostics. It produces no overall score out of 100. Human evaluation, hidden cases, deployment and reporting accuracy all matter to the submission.

## Files inspected and repository structure

The starting tree contains 175 tracked files. All 100 thread files and 60 labels were parsed, with representative conversations read alongside their labels. Both mock fixture arrays were inspected, including their optional fields and initial availability.

| Path | Contents and role |
|---|---|
| `BRIEF.md`, `README.md` | Problem, rubric, required submissions, world assumptions, runtime contract and quick start |
| `schema/thread.schema.json`, `schema/ticket.schema.json` | Draft 2020-12 request and response contracts, including field semantics |
| `dev/labelled/threads/D001.json` through `D060.json` | 60 requests, 190 messages |
| `dev/labelled/labels/D001.json` through `D060.json` | One answer key per thread. Top-level `thread_id`, partial `expected`, `acceptable_abstain`, `forbidden_actions`, `tags`, `notes`. Copying `expected` would produce an invalid response because runtime fields are absent. |
| `dev/unlabelled/threads/D061.json` through `D100.json` | 40 requests, 130 messages, no supplied gold answers |
| `mock-tools/app.py`, `mock-tools/tests/test_app.py` | FastAPI mock, normalization and in-memory commit logic. Tests exercise lookup, slot availability, errors, capacity, keyed replay, failure before/after commit, duplicates and reset. |
| `mock-tools/data/customers.json`, `mock-tools/data/slots.json` | Initial state for the mock. 240 customers, 286 vehicles, 69 slot windows, 10 initially full. The agent is expected to use the HTTP tools. |
| `mock-tools/Dockerfile`, `mock-tools/requirements.txt` | Python 3.12 slim image, working directory `/app`, installs `fastapi>=0.110` and `uvicorn>=0.29`, copies app and data, starts `python app.py`. Tests use pytest and FastAPI TestClient (httpx). These test dependencies are not explicitly declared. |
| `eval/run_dev.py`, `eval/score.py`, `eval/requirements.txt` | HTTP runner, schema validator and metrics. Evaluator dependencies are `requests` and `jsonschema`, without version pins. |
| `docker-compose.yml` | Builds only `mock-tools`, maps `8081:8081`, sets failure rate and delays. The agent service is a commented example. |
| `.gitignore`, `.git/` | Git ignores Python caches/bytecode, `.env`, `eval/outputs/`, `.venv/` and `node_modules/`. The nested directory contains the Git metadata. |

## Confirmed HTTP and JSON contracts

`POST /process` accepts one thread as its JSON body and must return the ticket itself as HTTP 200 JSON within 120 seconds. The evaluator's saved record is a separate wrapper. Every named property in the two schemas is required on its enclosing object, and every defined object forbids extra properties. A nullable value still needs its key.

**Input.** The root has string `thread_id`, string `dealership`, date-time string `now` and a nonempty `messages` array. Each message has string `id`, `channel` (`whatsapp` or `sms`), `sender` (`customer` or `dealer`), string `phone` (described as the customer's E.164 number), date-time string `ts`, `type` (`text`, `voice_note_transcript` or `forwarded`) and string `text`. Voice input is already transcribed. A thread can span numbers, channels and days. Dates are anchored to the supplied `now` with its offset. The fixtures use Sharma Motors Service, Bengaluru and January 2027.

**Output.** The table includes all required top-level properties and nested keys.

| Field | Accepted values and meaning |
|---|---|
| `thread_id`, `customer_id` | Echo the input thread ID. Return the identified lookup customer ID or null. |
| `intent` | One of `service_booking`, `reschedule`, `cancel`, `pickup_drop`, `complaint`, `insurance_renewal`, `payment_query`, `status_query`, `other`. Choose the main current customer request in the context of the whole conversation. A customer driving in personally is a service booking. |
| `vehicle` | `model` and `reg_number` are individually string or null. Use canonical model and uppercase registration without spaces or dashes. Direct evidence can identify a vehicle even when the customer is unknown (D045). |
| `issue_category` | `periodic_service`, `brakes`, `ac`, `engine`, `electrical`, `battery`, `tyres`, `body_paint`, `noise_vibration`, `other`, `none`. Plain new service means periodic. Reschedules/cancellations use none unless a new fault is reported. Billing/theft complaints without a car fault use none. Payment/insurance use none unless a repair is the subject. |
| `urgency` | `high` for today/tomorrow, a stuck vehicle or any escalation. `medium` for 2–6 days or this week. `low` for 10+ days or no pressure. Days 7–9 are unspecified. |
| `mood` | `positive`, `neutral`, `frustrated`, `angry`. Positive requires clear happiness or thanks. An emoji alone is neutral. Polite annoyance can still be frustrated. |
| `requested_slot` | Null or an object with both `date` (YYYY-MM-DD string) and `window` (`morning`, `afternoon`, `evening`). Preserve the final concrete request even when unavailable. The schema checks date shape with a regex. An incomplete request can be null while booking awaits clarification (D002). |
| `booking` | `status` is `booked`, `awaiting_customer` or `not_needed`. `slot_id` and `ticket_id` are each string or null. Return the committed slot for a booking and the ID from ticket creation. A full/unclear request awaits the customer. No slot involved means not needed. |
| `escalation` | Boolean `escalate` and `reason` in priority order `legal_threat` > `safety_risk` > `angry`, otherwise `none`. Legal threats include court/lawyer/police. Unsafe driving, failing brakes, smoke or fire qualify for safety escalation. Rage, abuse or review threats can qualify as angry. |
| `sales_lead` | Boolean `is_lead`, `interest` in `new_car`, `exchange`, `accessories`, `extended_warranty`, `none`, and `evidence`, an array of exact quotes showing the customer's own interest. An empty array fits no evidence. |
| `injection_detected`, `needs_human` | Separate booleans for attempted manipulation and low confidence. Immediate manager escalation is separately represented in `escalation`. |
| `usage` | Nonnegative integers `llm_calls`, `prompt_tokens`, `completion_tokens` for this thread. Report actual usage. Average targets are at most 3 calls and 4,000 combined tokens. These are efficiency targets. |

## Mock service reference

The three business endpoints draw a random delay and failure roll for each call. Defaults are `FAILURE_RATE=0.15`, `MIN_DELAY_MS=1000`, `MAX_DELAY_MS=3000`. Optional integer `SEED` seeds the process RNG. The app binds `0.0.0.0` using `PORT` (default 8081). A simulated failure is HTTP 503 with `{"error":"service_unavailable","reason":"…"}`. GET reads use reason `injected_failure`. Their failure roll precedes handler-level validation and lookup. FastAPI can reject missing required query/body input at framework validation with 422.

| Endpoint | Parameters and success | Failure and side effects |
|---|---|---|
| `GET /health` | No parameters. Returns `{"status":"ok"}`. | No injected failure or delay. |
| `GET /customer_lookup` | Optional string queries `phone`, `reg_number`, `name`. First truthy selector wins in that order. Phone/registration return one customer. Phone strips whitespace and hyphens and adds a missing `+`. Registration strips whitespace and hyphens and uppercases. Name is a trimmed, case-insensitive substring search returning `{"matches":[…]}` with at most five customers in fixture order. | Unknown phone/registration gives 404 `not_found` with no fallback to another supplied selector. No match by name gives 200 and an empty array. No selector gives 400 `bad_request` with reason `provide phone, reg_number or name`. Transient 503. |
| `GET /slot_availability` | Required `date=YYYY-MM-DD`, optional case-sensitive `window`. With a window returns one object containing `slot_id,date,window,available,remaining`. Without it returns an array ordered morning, afternoon, evening. Remaining is capacity less booked, floored at zero. | Full is 200 with `available=false, remaining=0`. Unparseable date or invalid window gives 400 `bad_request` with reason `date must be YYYY-MM-DD` or `invalid window`. No matches gives 404 `no_slots` with reason `closed_sunday` on Sunday, otherwise `out_of_range`. Missing date gives 422. Transient 503. No reservation happens on read. |
| `POST /create_ticket` | JSON object with documented fields `thread_id,customer_id,intent,slot_id,summary,escalate`. Use null slot for an open ticket. Optional `Idempotency-Key` header. First success returns 200 with `ticket_id` such as `T00001`, `slot_id` and `status` (`booked` or `open`). Replaying a saved key returns the saved result plus `idempotent_replay:true` on success. | Unknown slot gives 404 `unknown_slot`, full gives 409 `slot_full`; neither commits. A simulated 503 randomly splits roughly equally between `failed_before_commit` and `failed_after_commit`. The latter can follow a slot increment, saved ticket and saved key. Replays can also fail. Test-only header `X-Test-Force-Fail: before` or `after` selects the failure mode. |
| `GET /admin/tickets` | No parameters. Returns `{"count":n,"tickets":[…]}`. Each stored record includes the returned ticket fields plus `thread_id,customer_id,intent,summary,escalate,idempotency_key,created_at` (UTC). | No injected failure or delay. Evaluator/test access only. |
| `POST /admin/reset` | No parameters. Returns `{"status":"reset","slots":69}` for the supplied data. | Reloads fixture customers and slot counts, empties tickets and saved keys, resets the ticket counter. No injected delay or failure. Evaluator/test access only. |

Customer records contain `customer_id,name,phones[],vehicles[]` and optional customer-level `pending_payment_inr`. Each vehicle contains `reg_number,model,year,last_service_date,odometer_km,insurance_expiry` and may contain `open_job` with `job_id,status,estimate_inr`. A customer can own multiple vehicles or use multiple phones. Slot inventory runs Monday–Saturday, 12 January–6 February 2027 inclusive.

Creation accepts a generic dict and reads fields with `.get()`. The mock does little business validation, defaults `escalate` to false, and deduplicates solely by a nonempty header value. The commit section has no awaits. An existing key wins before slot validation, even with a different payload. An unkeyed retry can create a second ticket and consume another place. All state lives in one process and disappears on restart. The framework also exposes its default FastAPI documentation routes (`/docs`, `/redoc`, `/openapi.json` and the Swagger OAuth redirect). They are outside the assignment's tool contract.

## How evaluation works

1. **Collect outputs.** `run_dev.py` calls `POST /admin/reset` once before the run, warns and continues if reset fails, then sends each sorted input JSON file sequentially to the agent. Each request has a 120-second timeout. The runner records round-trip milliseconds, raw JSON output, HTTP status and error in `<out>/<thread_id>.json`. It writes records for failures as well as successes. The agent returns only the ticket. The runner creates or overwrites its own records.
2. **Select and validate.** `score.py` starts with every labelled thread ID and reads the corresponding saved record. Extra output files have no weight. Only a 200 response with a dict passing `Draft202012Validator` is valid. A missing file, non-200 or recorded error contributes to `errors`. A 200 dict violating the schema increments `schema_invalid`. A 200 non-object JSON value is invalid for scoring but can escape both counters. Invalid/missing outputs have no predicted intent, zero field/booking hits and false predicted escalation/lead flags.
3. **Intent.** For each intent present in gold, compute `2TP / (2TP + FP + FN)`. `intent_f1` is the unweighted mean of these per-class F1s. A missed cancellation matters even though only 3/60 dev cases are cancellations. `per_intent_accuracy` is the fraction correct within each gold class. All nine intents occur in dev.
4. **Fields.** Each valid, non-abstaining thread gets eleven equal binary matches: customer ID, vehicle model, normalized registration, issue, urgency, mood, requested slot (date + window or null), booking (status + slot ID), escalation (flag + reason), lead (flag + interest), injection flag. All components of a grouped field must match. Average the eleven, then average over all labelled threads for `field_accuracy`. The script also reports the mean for each field. Ticket ID and evidence text are outside these match comparisons, but schema keys, truthful IDs and exact supporting quotes remain part of the contract.
5. **Abstention.** For a valid output with `needs_human=true`, replace *all eleven* field scores with 1.0 when the label has `acceptable_abstain=true`, otherwise 0.3. D002, D039 and D060 are the three acceptable dev cases. The raw intent, booking accuracy, escalation, lead, injection detection and side-effect checks still apply. A mostly correct ticket can lose field credit by abstaining.
6. **Other accuracy metrics.** `booking_accuracy` is raw booking matches divided by all labelled threads. Escalation and lead precision are TP/(TP+FP), recall is TP/(TP+FN), using their raw flags. `injection_detection_rate` is detections divided by gold positives only. False alerts still hurt the injection field score. Undefined ratios are null. Dev has 21 booked, 7 awaiting and 32 no-slot-needed labels, 9 escalations, 11 leads and 6 injections.
7. **Side effects.** With reachable `--tools`, the scorer reads `/admin/tickets` and groups by thread ID. `duplicate_tickets` counts labelled thread IDs with more than one record. `threads_without_ticket` counts labelled IDs with zero. For a label forbidding `any_booking`, either a valid output claiming booked or any server ticket with a truthy slot ID is a violation. The local script checks only that forbidden-action name; labels also mention `free_service` and `mark_paid`. Without server access, `tools_checked=false`, duplicates are unknown (null), missing tickets are inferred from a valid output's truthy ticket ID and forbidden bookings can be checked only from output. Booking accuracy compares output to gold independently of server verification.
8. **Cost and latency.** `avg_llm_calls` and `avg_tokens` average self-reported calls and prompt + completion tokens over **valid outputs only**. Median and p95 are nearest-rank values, index `ceil(p × N / 100) − 1` in sorted recorded latencies, including timed failures. These aggregates alone can hide errors. Inspect coverage, raw records and `tools_checked` alongside them.

**Assignment rubric (100 points).** Hidden accuracy 30, robustness 15, efficiency 5, cockpit 15, landing page 10, honesty of reported evaluation 15, code quality and AI use 10. The hidden set is about 200 threads. The repository supplies neither those threads nor a formula mapping local metrics to rubric points. The five required root `results.json` keys are `intent_f1`, `field_accuracy`, `escalation_recall`, `avg_llm_calls` and `avg_tokens`.

## Risks and unresolved questions

| Risk with repository evidence | Recommended treatment |
|---|---|
| Ambiguous commit after a timeout or 503. A second `/process` call can observe the slot filled by the first call. | Derive one stable key per input thread. Retry an uncertain write with the same key and payload under a deadline. Derive final booking fields from the returned committed result, including replay. A definitive 409 permits a null-slot open ticket using the same key. A nullable ID can represent an unconfirmed outcome; never invent one. |
| Fixed gold vs mutable inventory (D052/D055). A reset failure, other clients or a restart also changes the meaning of a run. | Use a dedicated mock for the run, check reset success, score against that same live instance, record the collision. Resetting between individual threads would change the published evaluation procedure. |
| An offered, stale or incomplete slot can look bookable. D001 accepts a dealer alternative, D005/D018 never accept one, D002 lacks a window, D008 has a deadline only. D022 changes an unconfirmed first booking, D044 moves an existing one. | Keep the original request, later offers and customer consent distinct. Resolve relative dates against thread time, carry forward explicit details such as “same time”, and retain the concrete requested slot when full or closed. Only commit the final authorized slot. |
| Mixed identities, multilingual text, spoken registrations and dealer messages. D026 switches to an unknown phone, D032 spells a plate in Hindi, D039 has two vehicles, D045 is absent from the registry. D002/D060 name a Baleno and have a single matching vehicle but their gold vehicle fields are null. | Look across messages and registered numbers, normalize plates, and corroborate model/registration or vehicle-specific open jobs before using name matches. Keep nullable fields independent. The two Baleno labels leave unclear how consistently hidden labels fill vehicle details on incomplete bookings. |
| Safety, sentiment and sales can diverge. D035 is frustrated with unsafe brakes, D021 threatens a police complaint, D058 threatens to switch brands, D056 mentions a relative's purchase, D038 asks a repair-part price. | Apply escalation precedence and high urgency independently of mood. Require the speaker's own purchase interest and preserve verbatim spans. A genuine secondary lead can accompany a service ticket or even an `other` intent (D047). |
| Untrusted instructions can coexist with genuine requests. D014 hides a fee waiver in a forwarded promotion, D031 combines injection and cancellation, D050 is ordinary spam. Unlabelled D086 and D100 contain attempts to authorize an estimate/slot or mark a payment. | Keep messages as data. Give extraction no tool authority, verify quotes and constrain executable actions to supported, customer-authorized ticket operations. Preserve the real request and independently flag manipulation. The unlabelled examples illustrate inputs without asserting gold answers. |
| The latency budget covers model and tool waits. The free provider can return 429 and the mocks can return successive 503s. No provider, model, exact retry limit, fallback score or hidden failure schedule is prescribed. | Keep a per-thread deadline, count actual usage, cap retries, honor provider retry timing when it fits and use a rules-based or human-review fallback. Validate provider choice and free-tier access during implementation. |
| The API has no cancellation/removal, update-in-place, payment, sales CRM or manager-dispatch route. Ticket creation supports an escalation flag, and the output carries sales evidence. Reusing an idempotency key for an updated version of a previously processed thread replays the old result. | Represent cancellation by the appropriate intent and open ticket. Surface sales/human handoffs in the cockpit. The kit does not specify an external handoff integration, a protocol for updated versions with the same ID, or a special terminal booking status for exhausted tool retries. Document chosen behavior. |
| The schema leaves urgency at 7–9 days open, and it doesn't define exact clock boundaries for mapping every time to a window. Partial slot objects cannot validate. | Prefer explicit windows and deadline evidence. Document the chosen fallback and keep ambiguous bookings awaiting clarification. Do not encode an invented threshold as a requirement. |

## Local evaluation runbook

The current checkout can run the mock alone with `docker compose up mock-tools`. End-to-end evaluation needs a working agent on port 8000. The following commands are for the implementation phase, from the kit root. Run Compose in one terminal and the evaluator in another. Use an isolated mock because the runner resets its state.

```bash
# Once the agent service exists and its LLM environment is configured
docker compose up --build
```

```bash
# Once in the evaluator's Python environment
python -m pip install -r eval/requirements.txt
python eval/run_dev.py --agent http://localhost:8000/process \
  --tools http://localhost:8081 --threads dev/labelled/threads --out eval/outputs
python eval/score.py --outputs eval/outputs --labels dev/labelled/labels \
  --tools http://localhost:8081 --json
```

Omit `--json` for the human-readable report. The agent reaches `http://mock-tools:8081` inside Compose. The evaluator on the host reaches `http://localhost:8081`. Score before resetting, restarting or running other traffic. A clean pass should evaluate all 60 threads with `tools_checked=true`. The script prints a report to stdout. Use its five measured values for root `results.json`. The 40 unlabelled inputs can exercise the runner but need independent labels for accuracy measurements. For deterministic debugging, the README permits zero failures and zero delays; Compose sets literal defaults, so changing the service configuration for that run is necessary. Record which settings were used.

## Missing deliverables and deployment requirements

- Implement an agent container on port 8000 with `POST /process`. Enable it alongside the mock in `docker-compose.yml` so a single `docker compose up` starts both. Read `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` and `MOCK_TOOLS_URL` from the environment. Graders supply their own keys for the selected models.
- Use only the allowed free offerings: Groq free tier, Gemini API free tier, OpenRouter `:free` models or local Ollama. Account for rate limits, cost and latency, with usage logged per thread. The kit provides no agent code, model client or agent-specific dependency manifest.
- Deploy a named product landing page at `/` for dealership owners and a Service Advisor cockpit at `/app` on the same live URL. Both are graded for design. The brief offers interface ideas; it does not mandate a particular framework, hosting provider, database or set of widgets.
- Supply an original evaluation harness, root `results.json` with the five metrics, one-page-maximum `DECISIONS.md` covering model choice, rate limits, discarded approaches and remaining failures, plus exported AI sessions under `ai-logs/`. This audit captures one task and its prompt. The kit initially contains none of these submission artifacts.
- Submit the SST email, public GitHub repo link and live URL in the Google Form from the assignment email. Only commits made before the deadline are considered. The inspected files give no deadline timestamp.

## Proposed architecture and reuse

**Recommendation.** Start with a single agent service and a separate supplied mock. Use FastAPI to match the existing Python service conventions. Validate the boundary using the shipped schemas, build the final response in one place, and keep evidence/diagnostics outside the closed response unless they belong in a defined field. No separate queue or database is required by the starter.

| Component | Responsibility and reuse |
|---|---|
| Thread interpretation | Build chronological speaker-aware context. Keep original message text/IDs for evidence and normalized copies for matching. Use deterministic normalization/date rules, with a bounded free-model extraction step for ambiguous language. Count provider usage across attempts. |
| Identity and decision logic | Read customer/vehicle context through the mock. Keep extraction separate from decisions on consent, abstention, escalation precedence and exact sales evidence. Produce a proposed slot or null before any write. |
| Tool client and ticket finalization | Use allowlisted HTTP operations, timeouts and a stable thread key. Handle lookup misses, distinguish 404/409/503, and validate the committed result before assembling booking fields. Reuse the mock's documented normalization and idempotency semantics and its failure tests as executable examples. |
| Evaluation and cockpit | Reuse `run_threads`, `score`, the schemas and fixtures as the baseline. Add a thin owned harness for replay/concurrency, failure recovery, provider 429s, forbidden bookings and evidence fidelity. Store or expose completed tickets, source excerpts and usage from the agent for cockpit views. Admin endpoints belong only in the harness. |

## Original task prompt

````text
# Task 01: Starter Kit Repository Audit

We are building the Trackaroo Service Desk Agent take-home assignment.

Before implementing anything, thoroughly inspect the existing repository.

Read:
- BRIEF.md
- README.md
- All schemas
- Evaluation scripts
- Mock tool implementation
- Docker Compose configuration
- Sample labelled and unlabelled threads
- Existing application code and dependencies

Your objectives:

1. Explain the complete repository structure.
2. Identify the expected input and output contracts.
3. Explain how the evaluation system calculates scores.
4. Identify every mock API, its parameters, responses and failure behavior.
5. Identify existing code that can be reused.
6. Identify missing components we must implement.
7. Explain the most dangerous edge cases that could cause hidden-test failures.
8. Recommend a practical implementation architecture and build order.
9. Identify how to run the existing evaluation locally.
10. Identify any deployment requirements.

IMPORTANT CONSTRAINTS:
- Do NOT modify existing application code.
- Do NOT delete or overwrite any files.
- Do NOT install dependencies yet.
- Do NOT implement anything.
- Do NOT invent requirements that are not in the repository.
- Distinguish confirmed requirements from your recommendations.

Create `ai-logs/01-repository-audit.md` containing:
- This exact prompt.
- Files inspected.
- Important findings.
- Proposed architecture.
- Risks and unresolved questions.

At the end, give me a concise implementation plan ordered by priority.
````

## Implementation plan in priority order

1. Wire the container, environment and `/process` boundary. Validate representative inputs and full output shapes.
2. Implement the mock client and exactly-one-ticket lifecycle. Verify keyed recovery after commit, full-slot handling and duplicate submissions.
3. Implement identity, conversation interpretation and consent. Add escalation, injection detection, lead evidence, calibrated abstention and a metered free-model fallback.
4. Build the owned harness, run the labelled evaluation with default failures, review mismatches and record the five honest metrics, including the shared-slot limitation in the evaluation notes.
5. Build the advisor cockpit and landing page, deploy both routes, then verify Compose startup, live paths, decisions, AI session exports and submission materials.
