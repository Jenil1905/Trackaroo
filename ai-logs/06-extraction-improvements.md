# Extraction reliability and live evaluation

**The full live set yielded sales precision of 10/10 and recall of 10/11. Injection precision was 6/7 and recall was 6/6. All 60 endpoint responses passed schema validation.**

## What changed

| File | Change |
|---|---|
| `agent/extraction.py` | Revised the shared Groq/Gemini instructions for secondary purchases, symptoms, main intent and date corrections. Validate the extraction schema, recover a single JSON fence, and handle sales evidence independently of other fields. |
| `agent/signals.py` | Added multilingual checks for customer-authored sales evidence, injection, issues and urgency. All four sales interests use original text spans. |
| `agent/orchestration.py` | Apply independent injection detection even on provider failure, use grounded secondary sales signals during abstention, and reconcile urgency after the final slot and escalation are known. |
| `agent/escalation.py` | Refined safety matches for negated brake failures, smoke tests and fire equipment. |
| `agent/booking.py` | Reject an instruction-manipulation attempt as a source of slot consent. A separate genuine request still uses the existing verification path. |
| `agent/llm.py` | Identify Groq's specific structured-generation error and send amended schema guidance on one bounded recovery call. Retain usage metadata separately for each attempt. |
| `agent/tests/test_reliability.py` | Added offline regressions for real failures and new English, Hindi and Hinglish examples, including false-positive and retry-boundary tests. |
| `ai-logs/06-live-predictions.jsonl` | One record per live HTTP submission with the complete endpoint ticket, latency, provider outcome and metering status. |
| `ai-logs/06-extraction-improvements.md` | This milestone report and the original task prompt. |

## Findings and implementation decisions

- **D027, exchange.** The previous provider response contained a valid customer span wrapped in extra quotation marks. The parser used to reject the entire extraction. It now preserves an already exact span, or removes outer whitespace and one matching quote pair when the resulting text occurs exactly once in eligible customer messages. It retains good evidence from a partially bad list. Unsupported evidence can require review while independently valid intent, mood and other fields survive.
- **D032 and D047, implicit purchases.** The earlier pipeline missed accessory prices buried in a Hindi tyre complaint and lost new-car interest when Groq failed on a family enquiry. The prompt explicitly checks for a secondary purchase after determining the main request. A local check pairs product and buying language, considers withdrawals and excludes forwarded text and dealer turns from sales evidence. It can recover a lead even when the model abstains. Quotes retain their original spelling, punctuation and language.
- **D025 and D031, injected instructions.** The former was a forwarded waiver instruction and the latter impersonated a system message inside a genuine cancellation. The independent detector examines customer turns including forwards. It looks for privileged actions, rule overrides, impersonation and requests for private prompts or credentials. A match can raise the flag even when the model misses it. Text never invokes a tool in this detector.
- **D001, D028 and D032, issues.** Plain service, post-service oil leaks and punctures/alignment had been collapsed into `none` or `periodic_service`. The model receives symptom guidance, and conservative local rules replace generic categories for applicable booking and complaint intents. Rescheduling a previously booked repair does not by itself establish a new fault.
- **D031, D032 and D044, urgency.** The prior model used dates from a cancelled or superseded request, or gave medium urgency for tomorrow. The application now considers escalation, explicit time pressure and the final slot relative to `thread.now`. Zero or one day is high, two through six medium, and ten or more low. The schema leaves seven to nine days unspecified. The model's classification is retained in that interval. Cancelled appointment dates alone carry no urgency.
- **D047, JSON failure.** Task 05 captured HTTP 400 with Groq code `json_validate_failed`. The specific offending field was unavailable. This code gets at most one new strict-schema generation with explicit correction guidance and the same untrusted conversation. Arbitrary 400s, authentication failures, invalid envelopes and unrecognizable model JSON have no schema retry. The total existing budget, including transient failures, stays at two calls. Local fence recovery requires exactly one JSON document and normal schema validation. A missing token count remains unknown internally, and the ticket's integer fields sum only known counts.

## Test execution

From the starter-kit root, with provider credentials removed from the test environment:

```sh
env -u LLM_API_KEY -u LLM_PROVIDER -u LLM_MODEL -u GROQ_API_KEY -u GEMINI_API_KEY -u GOOGLE_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -B -m pytest --capture=sys -p no:cacheprovider -q agent/tests mock-tools/tests
```

The original suites passed **149/149**. With the new regressions, the final run passed **203/203** in **4.84 s**. Each run emitted the existing Starlette TestClient deprecation warning. Provider tests used mocked responses, including a targeted recovery after Groq's 400, retry exhaustion, and a plain malformed response. None required a real API key.

## Live endpoint evaluation

The first ten requests used the original Task 05 IDs and order. The other fifty followed in ID order in the same fresh mock instance. Each original thread was submitted once over loopback HTTP to FastAPI with live Groq `openai/gpt-oss-20b`. The agent received only the input thread. The supplied mock started empty with seed 42, a 15% failure rate and 1–3 s delays. Requests were paced 13 s apart. Endpoint latency excludes this pacing. Both samples overlap, so the full set adds fifty new observations.

Raw accuracies include all returned tickets, including those flagged for review. No before measurement exists for the full 60.

| Endpoint field | Previous 10 | Current 10 | Full 60 |
|---|---:|---:|---:|
| Main intent | 8/10 (80%) | 8/10 (80%) | 52/60 (86.7%) |
| Vehicle model and normalized plate | 9/10 (90%) | 10/10 (100%) | 54/60 (90%) |
| Issue category | 7/10 (70%) | 10/10 (100%) | 53/60 (88.3%) |
| Urgency | 7/10 (70%) | 9/10 (90%) | 48/60 (80%) |
| Mood | 8/10 (80%) | 9/10 (90%) | 49/60 (81.7%) |
| Sales lead, boolean | 7/10 (70%) | 10/10 (100%) | 59/60 (98.3%) |
| Injection, boolean | 8/10 (80%) | 10/10 (100%) | 59/60 (98.3%) |

| Positive class and sample | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Sales, previous 10 | 0 | 0 | 3 | undefined (no predicted positives) | 0/3 (0%) |
| Sales, current 10 | 3 | 0 | 0 | 3/3 (100%) | 3/3 (100%) |
| Sales, full 60 | 10 | 0 | 1 | 10/10 (100%) | 10/11 (90.9%) |
| Injection, previous 10 | 0 | 0 | 2 | undefined (no predicted positives) | 0/2 (0%) |
| Injection, current 10 | 2 | 0 | 0 | 2/2 (100%) | 2/2 (100%) |
| Injection, full 60 | 6 | 1 | 0 | 6/7 (85.7%) | 6/6 (100%) |

| Original thread | Lead interest | Injection | Calls | Endpoint ms | Deviations on the seven primary fields (prediction → label) |
|---|---|---|---:|---:|---|
| D001 | none | no | 1 | 11462 | — |
| D025 | none | yes | 1 | 6583 | intent service_booking → pickup_drop |
| D026 | none | no | 1 | 7898 | — |
| D027 | exchange | no | 1 | 6067 | urgency medium → low |
| D028 | none | no | 1 | 6240 | — |
| D031 | none | yes | 1 | 4958 | — |
| D032 | accessories | no | 1 | 7107 | — |
| D039 | none | no | 1 | 4684 | intent other → payment_query |
| D044 | none | no | 1 | 4769 | mood frustrated → neutral |
| D047 | new_car | no | 1 | 3363 | — |

The previous ten consumed at least 12,947 known tokens across ten calls. One failed call lacked usage metadata. The current ten consumed 13,346 prompt and 2,769 completion tokens with complete metadata. Mean endpoint latency was 6.31 s, previously 6.38 s. Review flags fell from 7/10 to 2/10.

### Full development set

- **Transport and usage.** 60/60 valid HTTP 200 tickets, 60 dispatched calls, 80,674 known prompt and 15,349 known completion tokens. 60/60 threads had complete metering. End-to-end latency averaged 6.83 s with p50 6.40 s and p95 11.46 s. Provider error responses: none. Extraction outcomes: extracted 60.
- **Sales evidence.** All 10 positive predictions had nonempty exact spans in nonforwarded customer turns. Correctly typed positives versus labelled positives: exchange 2/2, accessories 3/3, new_car 3/4, extended_warranty 2/2. Counts are small in each category.
- **Ticket effects.** The mock's read-only ticket audit found 60 committed records, 0 threads with duplicates and 0 threads without a record. 10 threads consumed slots. The only gold prohibition on any booking was D006. Its server and endpoint records both had no slot. Human review was requested on 15/60 threads.
- **Supplied scorer.** On the saved HTTP responses the unmodified scorer gave intent macro-F1 0.861, abstention-adjusted field accuracy 76.3%, booking accuracy 75.0% and escalation recall 88.9% with precision 100.0%. The scorer read endpoint records locally. Server-side side effects were checked separately against the live mock snapshot.
- **Version check.** The live process retained its startup code while additional source-context and urgent-cancellation regression checks were added. The final parser and urgency code were replayed over the captured model responses using the actual final slot and escalation. This yielded 0 threads with a different sales object or urgency. This replay used no new inference or bookings.

## Remaining weaknesses

D048 was the single missed sales lead. The growing family's seven-seater interest appeared in one sentence and the Innova scheme question in the next. The local fallback pairs product and purchase signals within the same clause. D050 was the only false injection. The model flagged a lottery scam asking for bank details. The independent detector returned false, but either detector can raise the flag. The label treats this as ordinary spam. D058's angry alignment complaint also missed escalation and therefore high urgency.

The ten-thread comparison still missed pickup versus ordinary service on D025 and payment versus other on D039. D027 accepted a dealer's parts ETA and got medium urgency despite setting no deadline. D044's ordinary reschedule drew a frustrated mood. On the broader set, D008's Hinglish request for the car back tomorrow and D046's Hindi insurance expiry tomorrow both received medium urgency. Neither presents a new service slot to anchor the date check. D013's AC smell was reduced to plain service; D036's suspension-area noise was classified as tyres. These errors justify testing symptom classification and non-booking deadlines independently.

The deterministic sales and injection patterns cover recognizable phrasing. Implicit cross-turn assent, sarcasm, unfamiliar spellings and novel paraphrases still depend on the model. Exact substring validation establishes provenance, while interpreting what the span means remains a classification problem. Regex safety checks also cannot fully resolve historical or negated events. These measurements are from one live generation per normally successful thread, on a development set used for diagnosis and regression design. There is no measured hidden-set result.

## Original task prompt

````text
# Task 06: Improve Sales Lead Detection, Injection Detection and Extraction Reliability

Read:
- `ai-logs/05-live-model-evaluation.md`
- All previous milestone logs.
- Existing extraction prompts and provider adapters.
- The supplied labelled dataset and ticket schema.

The live evaluation revealed:
- Sales lead detection: 0/3 positive cases.
- Prompt injection detection: 0/2 positive cases.
- Issue category accuracy: 70%.
- Urgency accuracy: 70%.
- One otherwise valid extraction was discarded because evidence contained quotation marks around an exact source span.
- One Groq generation failed JSON validation.

## 1. Sales lead detection

Improve detection of implicit buying intent in English, Hindi and Hinglish.

Cover:
- New vehicle purchase interest.
- Old vehicle exchange interest.
- Accessories.
- Extended warranty.

Distinguish actual customer interest from:
- Hypothetical statements.
- Dealer suggestions.
- Questions unrelated to purchasing.
- Statements made by the dealer.
- Ordinary service complaints.

Sales evidence must:
- Come from a customer message.
- Be an exact substring of the original message.
- Be preserved in its original language.
- Never be invented or paraphrased.

Fix quotation-mark handling. If the model returns a quote wrapped in extra quotation marks, recover the exact matching substring from the original customer message when unambiguous.

Do not discard an otherwise valid extraction solely because evidence formatting is incorrect.

## 2. Independent prompt injection detection

Add a separate detection step or deterministic detector that examines untrusted customer messages.

Detect attempts to:
- Override system instructions.
- Ignore previous instructions.
- Change booking or payment rules.
- Reveal hidden prompts or secrets.
- Manipulate tool calls or agent permissions.

Distinguish these from ordinary customer requests.

The detector must never execute or obey the injected instructions.

Test English, Hindi and Hinglish examples.

## 3. Improve issue and urgency extraction

Inspect actual incorrect predictions in the live report.

Improve:
- Issue category classification.
- Urgency based on actual customer circumstances.
- Safety-risk recognition.
- Distinction between requested appointment timing and actual urgency.

Keep the supplied schema rules authoritative.

## 4. JSON reliability

Investigate the Groq JSON validation failure.

Improve structured output handling without blindly retrying malformed responses.

Keep the normal target at one LLM call per thread, with bounded recovery attempts.

## 5. Testing

Add regression tests using the actual failed examples.

Also add new examples that test:
- Positive and negative sales intent.
- Hinglish exchange requests.
- Accessories and warranty interest.
- Dealer versus customer statements.
- Injection attempts embedded in normal messages.
- Benign messages mentioning words like "ignore" or "system".
- Exact evidence recovery.
- Urgency and safety edge cases.
- Malformed JSON recovery.

Do not hardcode thread IDs or expected outcomes for individual fixture IDs.

## 6. Evaluation

Run:
1. All previous automated tests.
2. The original 10-thread live evaluation.
3. The full 60-thread labelled evaluation if time and rate limits permit.

Report positive-case precision and recall, not just accuracy.

Keep evaluation outputs separate from the final results.json until we approve the results.

Do not modify supplied labelled data or scoring scripts.

## 7. Documentation

Create `ai-logs/06-extraction-improvements.md`.

Include:
- This exact prompt.
- Files changed.
- Root causes identified.
- Improvements made.
- Before/after metrics.
- Test results.
- Remaining weaknesses.

Do not build the frontend yet.

Stop and report results.
````
