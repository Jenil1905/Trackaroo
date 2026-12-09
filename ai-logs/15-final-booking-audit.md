# Final booking and submission audit

The applicant requested an audit against the original seven-category rubric. They clarified that the excluded component was hidden accuracy (30 points). The six remaining categories therefore total 70. Public deployment was deferred. The hidden set and a hosted service were not used in this audit.

## Booking changes

The month-name parser now uses an explicit four-digit year in either date order. A yearless date keeps its existing thread-year behavior. Reconciliation and consent read the same date. When the model only misstates the year of an otherwise unambiguous customer date and matching time window, the agent corrects it and still checks consent, review state and availability.

A fault-injected model consent label on “I'm not ready to book service tomorrow morning” previously consumed one slot in the original mock. Added a withdrawal check for “not [yet] ready to book/schedule/confirm”. Regression tests cover a refusal in the proposed consent turn and a later withdrawal. Both require zero slot lookups and zero reservations.

## Evidence

- With the explicit-year change alone, 66 focused dealership tests and 271 full-suite tests passed. With the two additional withdrawal regressions, **68 focused tests passed in 2.21 s and 273 full-suite tests passed in 11.80 s**. The full suite reported one existing Starlette test-client deprecation warning. Automated model responses were mocked.
- The original scorer reproduced all five root metrics exactly from the 60 captured development outputs. No new inference contributed to those scores. Booking matched 45/60 and only 10 of 21 expected bookings were confirmed. All 11 recorded sales evidence spans were found verbatim in customer messages. This replay omitted the historical tool server, so it cannot independently measure historical duplicates.
- Real Chrome verified advisor actions and persisted state, queue synchronization, sales evidence, error recovery and the landing CTA. Additional landing checks exercised both preview tabs, anchor targets and horizontal fit at 320, 390, 768 and 1440 px.
- Current Compose images built. Two disposable agent containers sharing SQLite recovered a receipt after a worker exited following mock commit. Two logical threads produced two model calls, two rows and two consumed slots.
- A fresh synthetic local Compose smoke with live Groq confirmed January 14, 2027 morning against a December 9, 2026 thread clock. It returned slot S0114M and ticket T00001 with one call and complete usage (1,222 prompt and 241 completion tokens). An identical request returned 200 with the replay header. Changed content returned 409. These are smoke observations, outside the development benchmark.
- The first restart probe reused a dynamically published host port and received connection refused. A fresh run looked up the port again after restart and verified that the same ticket, reviewed flag, resolved status and one advisor row survived. The original manual payload was not independently matched in the available volume snapshot. Temporary stacks used separate volumes and were removed.
- No changes were made to official fixtures, schemas, the mock, the evaluator, results.json or the captured predictions. The scan covered tracked working files and all 278 then-reachable Git blobs for credential patterns and configured secret values, without logging values. Local manual payloads were excluded from publication.

The mock's receipt map lasts one mock process. Cross-worker coordination assumes a shared local filesystem with POSIX locks. The advisor API is designed for a trusted network, and the default Compose mock port must be kept private for an internet-facing deployment. Exact official hidden-set performance, cross-browser behavior and live public deployment remain unverified.
