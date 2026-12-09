# Pre-deployment hardening and booking comparison

## Access and persistence

The prior ASGI app allowed anonymous cockpit reads, workflow edits and processing retries. One private-by-default ASGI middleware now authenticates those operations, the cockpit HTML, mounted cockpit assets and API documentation. Only the public product page, its assets, the favicon and health probe bypass it. Basic credentials come from the environment. Invalid or absent credentials receive 401, private responses disable caching and reject framing, and authenticated cross-site browser mutations receive 403. The shared account requires HTTPS for remote access and provides no individual attribution. The browser manages the credential challenge.

Compose publishes one loopback agent port. An internal bridge connects the agent to the mock. The mock has no host port or egress network. The agent retains provider egress. Health checks order startup. The advisor and mock each have a named local volume. A SQLite transaction serializes the mock ticket, keyed receipt and consumed capacity before returning success or an injected post-commit 503. Direct, unconfigured mock runs retain their original ephemeral behavior. The offline ledger importer preserves old ticket numbers and slot usage when the original complete ledger survives. Backups, access to the Docker host and upgrade prerequisites are documented in the README.

## Eleven expected bookings missed in the original run

All eleven archived tickets were open with an actual ticket ID and booking status awaiting_customer. All customer IDs matched their labels. The archive stores final fields and committed slots. It omits the provider’s chosen consent message ID, intermediate review reasons and HTTP attempt traces. “Free” below reconstructs capacity immediately before that case using the original slot fixture and earlier committed bookings in capture order. It cannot establish that an availability call occurred.

| Thread | Expected slot | Free | Evidence and decision |
|---|---|---:|---|
| D003 | Jan 18 morning | 5 | Customer explicitly rejects afternoon and requests Monday morning in Hindi. Correct customer, vehicle and corrected slot reached the ticket with human review set. The exact review trigger is unavailable. |
| D012 | Jan 21 afternoon | 2 | First customer message explicitly requests inspection. The last customer reply only acknowledges the dealer. The correct slot was extracted, review was false. Missing or unsuitable consent anchor is plausible. Slot exhaustion is ruled out. |
| D013 | Jan 13 evening | 2 | Customer changes from today to tomorrow evening and commits to bringing the Punch. Correct slot and vehicle, review false. Reproduced a deterministic failure to recognize the preceding vehicle-specific service visit as context. The fix still requires an affirmative customer turn. |
| D015 | Jan 25 morning | 1 | Customer accepts a single dealer offer. The parser interpreted “Sat sri akal” as Saturday as well as parsing Jan 25, making the dealer offer appear ambiguous. Greeting handling fixes this without dropping real Saturday requests. |
| D022 | Jan 22 afternoon | 3 | Customer rules out this Friday and requests next Friday at the same time. Archived Jan 15 disagreed with the label and review was set. The current consent parser can resolve Jan 22. A model/date disagreement still requires review. |
| D025 | Jan 20 afternoon | 2 | The customer explicitly requests pickup and later accepts the price. The model classified it as ordinary service. Both intents permit scheduling. The older explicit turn grounds the slot, while “Fine, go ahead” refers to a pickup acknowledgement without a recognized availability offer. The saved output cannot identify the selected anchor. Forwarded instructions cannot authorize service. |
| D040 | Jan 18 morning | 5 | Pickup was classified as ordinary service. The service vehicle and the prospective purchase vehicle were mixed up. Customer ID matched, vehicle did not, and review was set. Guessing the vehicle would be unsafe. |
| D044 | Jan 20 morning | 6 | A second-number Hinglish voice transcript moves an existing date to next Wednesday morning. Customer, vehicle, intent and final slot matched. Review was set. Neither identity ambiguity nor a transient tool error can be established from the archive. |
| D045 | Jan 15 evening | 2 | Initial message asks availability. The dealer proposes a single slot. Customer replies with their name, then “Pls book it.” and an accessories question. Reproduced a deterministic acceptance check that only recognized affirmations at the start of the turn. A standalone explicit booking sentence now qualifies. |
| D053 | Jan 21 afternoon | 2 | Customer moves the 20th to the 21st in Hinglish. The archive retained the 20th, classified the change as ordinary service and flagged review. Reproduced the parser recognizing only the old day in “20 ko ... usko 21 kar do”. The replacement day now participates in consent validation. |
| D055 | Jan 18 evening | 0 | Sunday was closed. The customer explicitly accepted Monday evening pickup. D052 had already used the only remaining Monday-evening space. Review was also set. The labelled booking could not safely be made in the observed order. |

The pipeline still requires a customer-authored consent turn, an available reconciled slot and identity checks. New regressions include hypothetical booking, mixed requests, a later confirmation condition and ambiguous offers. The test harness deliberately supplies an incorrect positive consent label to verify the tool cannot reserve a slot on an availability question alone.

## Verification

- Full offline pytest suite, 296 passed with one existing Starlette test-client deprecation warning. Focused authorization, dealership, idempotency, legacy-receipt and durable-mock tests, 120 passed.
- Two concurrent agent containers shared one extraction and reservation. An in-flight changed payload received 409. A peer recovered T00002 after the owner exited between the external commit and local finalization. An availability-only request received an open ticket and consumed no slot even with an affirmative model label. Three threads produced three records and two reserved slots.
- The advisor restart check preserved 60 imported records, one reviewed and resolved ticket, version and counts. An isolated Compose project verified private mock access from the agent, denied direct connection from a container on the other bridge, published no mock port and returned 401 for anonymous cockpit access. Recreating the mock after a forced committed-503 preserved T00001 and exactly one capacity decrement. The seed, slot and receipt tests used disposable state.
- Clean Docker builds succeeded. Chrome verified the public gallery, working CTA, private cockpit, sales and attention views, durable handling actions, stale-version recovery and layout at 320, 390, 768 and 1440 pixels. Both 1440 × 900 WebP previews were captured from a new synthetic database with four phone-free rows. The first capture attempt exposed a JavaScript test-string quoting error, which was corrected before capture and the final browser run.
- The companion Codex evidence file contains six selected public messages from a local session recording. Historical milestone documents are implementation logs. A complete native interactive export requires an idle session and redaction before publication.

## Fresh development evaluation

The original supplied scorer evaluated 60 newly generated Groq outputs against the untouched labels and the live disposable mock ledger. Agent and mock ran on separate ephemeral loopback ports. The run used the archived input order, the same model, 13-second start spacing, seed 42, 15% injected failures, and 1–3 second mock delays. Each thread was submitted once with Basic authentication to an initially empty advisor database. Fresh model generations and earlier code changes since the archive prevent attribution of the overall score change to one rule.

| Metric | Original archive | Fresh run |
|---|---:|---:|
| Official booking accuracy | 45/60 (75.00%) | 44/60 (73.33%) |
| Expected appointments actually booked on the labelled slot (diagnostic) | 10/21 | 9/21 |
| Intent macro F1 | 0.861184 | 0.855721 |
| Field accuracy | 0.762879 | 0.723788 |
| Escalation recall | 8/9 | 8/9 |
| Average calls / tokens | 1.00 / 1,600.38 | 1.00 / 1,615.55 |
| Endpoint latency p50 / p95 | 6.397 s / 11.462 s | 6.269 s / 11.108 s |
| Duplicate / forbidden / missing tickets | 0 / 0 / 0 | 0 / 0 / 0 |
| Invalid schema / HTTP errors | 0 / 0 | 0 / 0 |

D013, D015 and D053 recovered the exact labelled slots. The other eight original misses remained pending. Four bookings from the earlier run no longer confirmed. D032 entered review with the right slot, D057 entered review without a slot, D014 stayed pending with the right slot and D059 produced a reschedule ticket with no requested slot. All nine fresh bookings matched the expected slot. Among the other status comparisons, D029 and D035 became correct while D048 and D056 became incorrect. Those four changes canceled out in the total. The official booking score also counts correctly handled non-booking threads.

The live process was started after the four booking fixes. During that run the final guard was tightened for hypothetical or question-only consent and the “usko” rule was restricted to a previously stated day. A separate exhaustive check on all 190 message IDs in the 60 fixture threads found identical parsed dates, withdrawal flags and consent decisions between the measured parser and the final parser. The final guards also ran in the offline suite and two-worker Docker smoke. No second generation or best-of selection was used.

The comparison capture stores the exact response, HTTP status, latency and actual mock receipt slot list for each ID. It omits input conversations and internal receipt keys. The following command replays output-based metrics without a model credential. The original live scorer invocation also supplied `--tools <isolated-mock-url>` to check duplicates and forbidden actions.

```sh
stage=$(mktemp -d)
python - "$stage" <<'PYTHON'
import json, pathlib, sys
for line in pathlib.Path("ai-logs/16-live-comparison.jsonl").read_text().splitlines():
    row = json.loads(line)
    (pathlib.Path(sys.argv[1]) / (row["thread_id"] + ".json")).write_text(json.dumps(row))
PYTHON
python eval/score.py --outputs "$stage" --labels dev/labelled/labels --json
```

The five submitted root metrics remain the original measured benchmark. The new capture and report are separate. Public deployment and hidden-set performance were not tested.

## Local cutover

The old containers had already stopped before a live ledger export was possible. The old mock used RAM and its access log recorded one successful create request in its last lifetime. The operator confirmed these were development transactions and authorized a fresh mock. No historical mock receipt was reconstructed.

The original advisor volume stayed in place. A private owner-only backup passed SQLite integrity checking. Before and after cutover, all 66 complete request rows (including conversation, ticket, review, handling and version), the imports table and the pending-submissions table matched by SHA-256 and count. There were zero pending submissions. The new mock volume has exactly the 69 supplied slot records with their original booked/capacity counts, zero created tickets and zero receipt keys. Historical advisor ticket references remain in their original records. They belong to the previous test inventory generation.

A smoke stage at the local application address used temporary databases and live Groq. Explicit consent booked S0114M as T00001 with one model call. A replay returned the same result, a changed payload returned 409, and an availability-only inquiry consumed no capacity. These smoke transactions were discarded with their temporary containers before attaching the original advisor database. The final installation passed public health, agent-to-mock health, authorized list/detail/summary, archived replay and changed-payload rejection. Chrome followed the CTA, completed the real HTTP Basic challenge and reloaded the preserved queue. The agent publishes only 127.0.0.1:8000 and the mock has no published port. No existing volume was deleted.
