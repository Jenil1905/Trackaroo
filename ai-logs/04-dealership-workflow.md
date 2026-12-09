# Dealership workflow and safe ticket creation

## Result

`POST /process` now resolves customer and vehicle information, applies escalation rules, checks a requested appointment and creates a keyed ticket. Its final schema-validated response includes the mock's confirmed IDs and the extraction stage's usage, sales evidence and injection flag. The full suite passed **149 tests in 4.69 seconds**. The committed-503 and lost-reply tests each observed two identical writes, one saved ticket and one consumed place.

## Files changed

| File | Responsibility |
|---|---|
| `agent/api.py`, `agent/orchestration.py` | Pass the lifespan-managed tools into the production processing path and finalize the ticket after extraction. Extraction-only unit tests can still exercise the model stage independently. |
| `agent/extraction.py` | Request the customer message ID authorizing the final choice. Preserve an incomplete service request for review if the proposed calendar date is impossible. |
| `agent/customers.py` | Reconcile exact phone/plate lookup results, grounded name searches and authoritative vehicle records. |
| `agent/booking.py` | Check consent, dates and windows against chronological message evidence and identify explicit cancellations. |
| `agent/escalation.py` | Apply priority across legal threats, safety risks and anger. |
| `agent/tools.py` | Add bounded customer, slot and ticket HTTP operations, stable keys and receipt validation. |
| `agent/dealership.py` | Coordinate lookup, slot decisions, keyed writes, conflict recovery and the final booking state. |
| `agent/tests/conftest.py`, `agent/tests/test_foundation.py`, `agent/tests/test_understanding.py` | Isolate prior endpoint and provider tests from external tools and update the expected confirmed open ticket. |
| `agent/tests/test_dealership.py` | Exercise workflow behavior using the supplied FastAPI mock in memory. Inject faults at the HTTP boundary. |
| `.env` (local, ignored, mode 0600) | Configure Compose for Groq and the `openai/gpt-oss-20b` model. The credential value is omitted here. |
| `ai-logs/04-dealership-workflow.md` | This milestone record. |

## Workflow architecture

1. **Interpret the whole thread.** The existing model pipeline returns validated fields and internal clues, including the customer turn that authorized a slot. The application owns the booking object, IDs and usage.
2. **Resolve identity.** Query distinct customer phone numbers and any grounded normalized plate. Conflicting exact customer records cause human review. If those lookups miss, a name from the customer's text can be searched. Multiple name matches remain unresolved. For a known customer, use the matching registry vehicle, or the sole vehicle when appropriate. An unknown customer can still supply a literal model or registration. A 404 alone does not prevent a clearly authorized appointment.
3. **Decide escalation.** Evaluate customer-authored, non-forwarded text together with extraction signals. Legal threats outrank unsafe conditions, which outrank anger. Set high urgency for every escalation and send the boolean in the ticket write. Polite frustration by itself leaves escalation off.
4. **Verify the final appointment.** Only service bookings, reschedules and pickup/drop requests can consume capacity. A proposed slot needs a real customer turn with scheduling intent, a supported date and a window. The checker resolves relative terms from the date and offset in `thread.now`, handles explicit acceptance of an unambiguous dealer offer, and checks for later corrections or withdrawal. Conflicting extracted and independently grounded slots go to review. Past dates and Sundays are excluded. Only the verified date/window pair is sent to `GET /slot_availability`. Full, missing or unclear choices produce an open ticket with `awaiting_customer`. A cancellation or an unrelated query creates an open ticket with `not_needed`.
5. **Apply the commit receipt.** Submit the requested slot ID only if the lookup returns that exact date/window as available. The final ticket and slot IDs come from a valid create response. This also applies when a duplicate submission sees the last place already taken by its original write.

## Idempotency and failure recovery

The key is `trackaroo-ticket-v1-` followed by the SHA-256 digest of the input thread ID encoded in UTF-8. It excludes dates, slot IDs, customer IDs, attempt counts, model outputs and process-local state. Separate Python processes with different hash seeds produced the same key.

The supplied mock checks the saved key **before** validating capacity, and stores the receipt and consumes capacity in the same commit section. It may then reply 503. Every transient create retry sends the same body and key. An explicit slot conflict (409) or unknown-slot rejection (404) means that write did not commit. The workflow then submits an open ticket with null slot and the same key. A duplicate can therefore recover an earlier booked receipt even when its current request carries a null slot. A replay at odds with the current decision is flagged for review.

| Outcome | Behavior |
|---|---|
| Tool 503, timeout or lost connection | At most two attempts per read and three per create payload, with a five-second wall-clock bound per attempt and short backoff. Identity and availability work together have a 30-second budget. |
| Read failures exhaust their budget | Mark human review and attempt a keyed open ticket. |
| Slot unavailable, Sunday, or concurrent 409 | Preserve the request, keep the booking awaiting the customer and create an open ticket. No alternative slot is requested. |
| Create returns a confirmed booked/open receipt | Copy its ticket and slot IDs. Only a confirmed booked receipt reports `booked`. |
| All create acknowledgments are lost or unusable | Return human review and null IDs. The write may have committed. Resubmitting the same thread uses the same key and can recover its receipt. |

The production agent uses only `/customer_lookup`, `/slot_availability` and `/create_ticket` in this workflow. The integration tests assert this endpoint allowlist and inspect the in-process mock state directly.

## Verification

```bash
env -u LLM_API_KEY -u LLM_PROVIDER -u LLM_MODEL \
    -u GROQ_API_KEY -u GEMINI_API_KEY -u GOOGLE_API_KEY \
    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -B -m pytest \
    --capture=sys -p no:cacheprovider -q agent/tests mock-tools/tests
```

The final run included the prior 111 cases and 38 new workflow cases. The one warning was the existing Starlette HTTPX TestClient deprecation. The tests used controlled extraction responses and the actual supplied mock implementation. They covered exact and ambiguous identity, 404/503, date correction, missing consent, cancellations, escalation priority, slot conflicts, concurrent submissions, committed 503s, timeouts after commit, exhausted recovery and cross-process key stability. A public-route test exercised request validation through the final confirmed booking. No live model calls were made.

`docker compose config --services` listed the agent and mock. Git checks showed no changes in the supplied schemas, fixture data, mock implementation or evaluation scripts. The filesystem still had zero user-available space, so writes used offline, file-scoped container mounts.

## Known limitations

- The mock supports creating a ticket and optionally reserving a new slot. It offers no operation to release or move a previous reservation. A cancellation is recorded as an open ticket. A reschedule can reserve the newly authorized slot.
- The mock stores keys, receipts and bookings in memory. Restarting the agent preserves replay behavior against the same mock. Resetting or restarting the mock erases that history. A reused thread ID with changed content retrieves its original receipt.
- The consent checker covers common English, Hindi and Hinglish scheduling expressions. Unrecognized or ambiguous phrasing can require clarification even when a person could infer the intended time. Model accuracy and live Groq authentication were not measured in this run.

## Original task prompt

The credential is the sole redaction, as requested.

````text
# Task 04: Implement Dealership Workflow and Safe Ticket Creation

Read all previous audit and implementation logs before changing code.

Implement the actual business workflow connecting conversation extraction to the dealership mock APIs.

## 1. Customer resolution

Use the existing customer_lookup endpoint.

- Prefer exact phone or registration-number matches.
- Normalize registration numbers consistently.
- Use returned customer and vehicle information as authoritative.
- Do not invent customer IDs or vehicle details.
- Handle 404 and ambiguous matches safely.
- Do not select an arbitrary customer from multiple name matches.

## 2. Booking logic

Implement slot lookup and booking using the existing mock APIs.

Rules:
- Only book when the customer explicitly requested a service appointment.
- Never invent a date or time window.
- Resolve relative dates against `thread.now`, not the machine's current date.
- Handle date corrections using the final customer request.
- Respect Sunday closures and unavailable slots.
- A full slot must produce `awaiting_customer`.
- Never silently substitute another slot.
- Rescheduling and cancellation must reflect the latest request.
- Do not create a booking for payment, insurance or unrelated queries.

## 3. Escalation

Implement deterministic escalation rules from the supplied ticket schema.

Priority:
1. Legal threat.
2. Safety risk.
3. Angry customer.
4. No escalation.

Safety risks include brakes failing, smoke, fire and unsafe-to-drive conditions.

A frustrated but polite customer must not automatically be classified as angry.

## 4. Ticket creation and idempotency

This is critical.

The mock create_ticket endpoint can return HTTP 503 after saving the ticket and consuming a slot.

Requirements:
- Generate a stable idempotency key for each thread.
- Reuse the exact same key across every retry and duplicate submission.
- The key must remain stable across application restarts.
- Never generate a new key for a retry.
- Respect HTTP 409 slot conflicts.
- Do not blindly retry with a different key.
- Handle ambiguous network failures safely.
- Never create multiple tickets for one thread.
- Never call `/admin/*` endpoints.

Inspect the mock-tool implementation to confirm the exact idempotency behavior before implementing retries.

Test committed-503 recovery specifically: simulate a create_ticket request that commits successfully but returns 503, then verify that retrying with the same key does not create a duplicate.

## 5. Ticket output

Populate all fields according to the supplied ticket schema.

The final output must accurately reflect:
- Resolved customer and vehicle.
- Final intent and issue.
- Urgency and mood.
- Requested slot.
- Actual booking status.
- Actual ticket and slot IDs.
- Escalation decision.
- Sales lead evidence.
- Injection detection.
- Per-thread LLM usage.

Never claim a booking succeeded unless the tool confirms it.

## 6. Failure handling

Test:
- Customer lookup 404.
- Tool HTTP 503.
- Slot unavailable.
- Slot conflict 409.
- Create-ticket committed 503.
- Duplicate submissions.
- Network timeout after request dispatch.
- Ambiguous customer identity.
- Invalid requested date.
- Missing booking consent.

Use bounded retries and preserve idempotency.

## 7. Automated tests

Add tests for:
- Normal service booking.
- No booking requested.
- Rescheduling.
- Cancellation.
- Full slot.
- Sunday closure.
- Legal threat.
- Safety risk.
- Angry customer.
- Frustrated but polite customer.
- Customer not found.
- Duplicate thread submission.
- Committed-503 recovery.
- Same idempotency key across retries.
- Date resolution using thread.now.

Run the existing test suites too.

Do not make real model API calls during automated tests.

## 8. Documentation

Create `ai-logs/04-dealership-workflow.md` containing:
- This exact prompt.
- Files changed.
- Workflow architecture.
- Idempotency implementation.
- Failure recovery behavior.
- Test results.
- Known limitations.

Do not modify supplied schemas, labelled fixtures or evaluation scripts.

Do not start building the frontend.

Stop after this milestone and report the actual results. [REDACTED] this is the groq api key implement it but do not add inside log files or anywhere else simply add it in the env file
````
