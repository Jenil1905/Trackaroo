# Task 14 — Duplicate thread protection and data integrity

## Root cause

Previously, every valid POST ran extraction and the dealership workflow before writing to SQLite. The mock reused a ticket key derived from the thread ID, but the advisor store used an upsert that replaced the saved conversation and ticket. An unrelated conversation could therefore acquire an existing receipt and replace the advisor's source data.

## Client contract

| Submission to POST /process | Result |
| --- | --- |
| First valid submission for an ID | Claims the ID before calling the provider or tools. Returns the schema-valid ticket on completion, HTTP 200 with `X-Idempotent-Replay: false`. |
| Same ID and identical validated payload | Returns the original ticket and usage, HTTP 200 with `X-Idempotent-Replay: true`. No additional provider call, ticket, slot reservation or advisor update. |
| Same ID with different validated content, even while processing | HTTP 409 with “Thread ID already exists with different content.” No provider or mock calls for the conflicting request. |
| Identical request already running, or ticket outcome uncertain | A matching caller normally waits for completion. A wait exceeding the lock deadline or an unconfirmed ticket write returns HTTP 503 with `Retry-After: 1`. Retry with the same ID and exact original body. |
| Invalid request | HTTP 400 for malformed JSON, 415 for unsupported media types, 422 for invalid thread data, before reserving an ID. |

The fingerprint is SHA-256 of canonical UTF-8 JSON for the entire validated thread. JSON whitespace, escaping and object-key order do not change it. Message order, text, optional fields and the supplied timestamp strings (including `now`) are part of the submission. Clients must retain that original payload for retries. A genuinely new conversation requires its own ID. Ticket JSON still conforms to the supplied schema.

Validation rejects blank thread IDs, duplicate message IDs within one thread, invalid timestamps and malformed messages. Literal Unicode and punctuation in IDs are supported. All 60 labelled and 40 unlabelled fixture threads were inspected for compatibility.

## Database and workflow

- Startup migrates the existing SQLite file transactionally and backfills fingerprints from the original JSON currently in each row. The unique thread-ID constraint remains. Finalized rows also store usage completeness. Legacy usage completeness is unknown if unavailable.
- A pending-submissions table with a primary key on thread ID records ownership of each payload and its prepared ticket plan. Short SQLite write transactions check the completed and pending tables together. Workers sharing the local database use kernel file locks beside it, recheck the claim after acquiring a lock and release the lock on exit or process death. Network calls run outside SQLite write transactions.
- Before calling the ticket tool, the agent saves the draft, resolved customer name, selected slot and usage status. Recovery uses that plan and the original deterministic mock idempotency key. If a slot conflict requires creating an open ticket, that revised plan is also saved before dispatch.
- Finalization inserts one advisor record and removes the corresponding pending reservation in one transaction. Database triggers protect finalized source data against accidental overwrites. Advisor actions still update their own status, review and version fields. Importing captured history also respects existing claims.
- Existing confirmed results can be replayed while the mock or provider is unavailable. An evaluation intended to measure fresh inference needs its own disposable database with history import disabled.

## Verification

| Check executed | Actual result |
| --- | --- |
| Full offline pytest suite, `agent/tests mock-tools/tests` | 253 passed in 14.16 s. One Starlette test-client deprecation warning. |
| Focused pytest run, `agent/tests/test_idempotency.py` | 22 passed in 3.83 s, included in the full-suite count. Same deprecation warning. |
| Real Chrome, `node agent/tests/cockpit_browser.mjs` | Passed at 320, 390, 768 and 1440 px, including failure and conflict handling. No unexpected console or network errors. |
| `docker compose build agent` and `docker compose up -d --no-deps agent` | Agent rebuilt and started on its existing volume. Landing page, cockpit and health endpoint returned HTTP 200. |
| `python3 -B agent/tests/check_duplicate_workers.py trackaroo_starter_kit-agent trackaroo_starter_kit-mock-tools` | Two agent containers sharing SQLite, one isolated original mock and an offline provider. Overlapping identical calls shared a ticket. An in-flight conflicting call returned 409. After a worker exited between mock commit and local finalization, its peer recovered ticket T00002. Across two logical threads there were exactly two extractions, two advisor records and two consumed slots. |
| Existing-volume migration and replay | The checksum across all 64 advisor details was identical before and after upgrade. All 64 stored fingerprints matched recomputation. The exact saved MANUAL-TEST-003 request returned 200 with the replay header. Changing its message text returned 409. Its complete SQLite row stayed byte-for-byte identical and there were no pending submissions afterward. |
| Git checks | `git diff --check` passed. Supplied fixtures, schemas, evaluator, mock tools, captured evaluation outputs and root results.json were unchanged. |

Pytest ran with provider credentials unset and third-party plugin autoload disabled. Regression coverage includes key reordering, advisor status and review preservation, concurrent identical and conflicting submissions, committed-503 and timeout-after-commit recovery, legacy migration, direct SQL overwrite protection, and a slot conflict followed by loss of the open-ticket response.

## Files changed

- API and validation — `agent/api.py`, `agent/models.py`, `agent/booking.py`, `agent/signals.py`.
- Persistence and orchestration — `agent/advisor_store.py`, `agent/submissions.py`, `agent/orchestration.py`, `agent/dealership.py`.
- Tests — `agent/tests/conftest.py`, `agent/tests/test_advisor.py`, `agent/tests/test_dealership.py`, `agent/tests/test_demo_calendar.py`, `agent/tests/test_foundation.py`, `agent/tests/test_idempotency.py`, `agent/tests/check_duplicate_workers.py`.
- Operations and documentation — `.gitignore`, `README.md`, `DECISIONS.md`, `ai-logs/14-duplicate-thread-protection.md`.

## Remaining limitations

The migration protects what was present at upgrade time. Recovering an earlier conversation overwritten by the old implementation requires an independent copy. Workers must share the same local SQLite volume and POSIX file locks. A crash before the first plan checkpoint can require another extraction on retry, but no ticket has been dispatched at that point. The supplied mock keeps its own idempotency receipts in memory. If the mock loses that memory while the agent still lacks confirmation, the agent cannot independently establish the fate of the previous remote ticket.

## Task 14.1 — Legacy incomplete ticket recovery

The old HTTP workflow supplied a dealership client on every persisted request. Its finalizer attempted an open ticket even when no service slot was requested. After exhausting create retries it could save the draft with a null ticket ID and an unknown remote outcome. A null ID is legitimate during extraction and in a pending plan. The extraction-only milestones predated advisor persistence, and the 60 imported development tickets all have receipts.

The migration adds a virtual SQLite column, `ticket_receipt_missing`, derived from the immutable ticket in the advisor requests table. It leaves the existing columns intact. An identical confirmed record replays with HTTP 200. An identical legacy advisor record without a receipt now returns HTTP 409 with `detail.code = legacy_ticket_unconfirmed`. It requires dealership reconciliation. A different payload still receives the original content-conflict error. A draft in `pending_submissions` retains its normal checkpoint recovery path.

The supplied mock keeps receipts in process memory. Its permitted API has no read-only receipt lookup by idempotency key. Calling its create endpoint could issue a ticket if the key is absent, and a legacy row has no durable dispatch plan. The agent therefore makes zero model or mock calls on an unresolved legacy replay, even when the receipt happens to remain in mock memory.

Files changed for this follow-up: `agent/advisor_store.py`, `agent/api.py`, `agent/tests/test_legacy_receipts.py`, `README.md`, and this report.

Verification:

- Full offline agent and mock suites: **260 passed in 17.12 s**, including seven new cases. One existing Starlette test-client deprecation warning.
- The tests lost all three HTTP replies after the original mock committed T00001. They checked both old and already-Task-14 schemas, with the receipt present or lost, across two startups. Every original advisor column, ticket count and slot count stayed unchanged across replay. Separate cases exercised confirmed and unconfirmed open tickets and a legitimate pending draft.
- `docker compose build agent` succeeded. The two-worker test recovered T00002 after a worker exited between mock commit and SQLite finalization. Two logical requests produced two advisor records, two model calls and two consumed slots.
- On a disposable copy of the current 64 records, two migrations preserved every original column and every saved ticket replayed exactly. Zero records required reconciliation. SHA-256 of the ordered original request columns was `57c121c68daa6b438f157b15ce42e6780e6025e0447d3c92850b96c3f8896c81`. The source volume was mounted read-only.
- The Git index was empty. Official fixtures, schemas, mock tools, scoring scripts, captured predictions and root evaluation results matched HEAD.
