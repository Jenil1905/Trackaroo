# Task 13 — Advisor cockpit, demo dates and weekday corrections

## Advisor workflow

The green sidebar now contains Active requests, Needs attention, Awaiting booking, Completed, All requests and Sales opportunities. Each count reads the existing transactional summary. The secondary handling-status or sales-interest dropdown sits beside the main queue heading and remains available with the sidebar collapsed. The workspace no longer repeats those controls as metric cards and a queue dropdown.

The expanded sidebar gives the Trackaroo wordmark and collapse button separate space and uses larger navigation labels. In the collapsed header, the brand symbol doubles as the expand button and reveals its toggle icon on hover or keyboard focus. The button has an accessible name, expanded state and tooltip. Its preference is stored separately for small and large screens. On phones the compact navigation fits in one row. Selecting a request opens a dedicated detail view with a Back to requests button. Laptops retain the wider two-panel layout. Rows lead with the customer, vehicle, issue, urgency and handling status, then a relevant next action when available. New tickets without a specific action omit the generic reading instruction. The detail panel retains the full conversation, escalation reason, booking facts, review and advisor actions. The Details tab identifies Thread ID, Ticket ID and the customer ID when known.

## Date correction

Test 1 originally returned Wednesday, January 20 for “Next Friday morning ka slot mil sakta hai?” on Wednesday, January 13. The workflow checked extracted dates only when resolving a bookable, consented appointment. An availability question or a request already marked for review could expose a valid-looking but incorrect model date.

Extraction now resolves recognized customer scheduling language against the calendar date in the supplied offset of `thread.now` before customer lookup or booking. Next Friday means the next occurrence of Friday. A Friday request made on Friday means seven days later when qualified by “next”, and today when qualified by “this”. “Next week Friday” specifies Friday in the next calendar week. A range such as “next week” alone, conflicting choices, and a passed “this Friday” require clarification. Model disagreement can correct the requested slot while keeping the ticket pending review. Clarification and customer consent are still enforced separately from slot availability and keyed ticket creation.

A mocked provider returning January 20 for the original January 13 input produced **Friday, January 15, 2027, morning**. The availability question remained pending and made zero slot-availability calls. The three previously saved manual records were preserved as evidence of the original runs, including Test 1’s original January 20 result.

## Archive and new manual data

The 60 captured development threads have source activity on January 11–16, 2027 and requested appointments through January 26. The cockpit uses a fixed seven-week display shift on imported archive rows. This preserves weekdays, ordering, message intervals and displayed time of day. In the running application activity spans **November 23–28, 2026** and requested appointments span **November 25–December 8, 2026**. Archive detail is labelled **Demo archive**. The list sorts on the same calendar it displays.

The import stores a presentation offset in the advisor overview. A one-time upgrade identifies legacy archive rows by comparing both their original thread and ticket with the captured data. The upgrade preserves original datetime fields, ticket and slot references, messages, handling status, review and version. Live writes use an ordinary overview without the archive marker. The advisor API continues to return original source timestamps and requested dates. The evaluator, fixtures, labels, captured predictions and root results have no diff.

The three local JSON files found during inspection are recordings of already submitted requests. The new manual generator takes any such recording, assigns a fresh ID, and uses the actual current instant for both the latest message and the thread clock. Older messages retain their spacing. The timezone comes from the command option or local TZ setting and defaults to Asia/Kolkata. The README documents generation and submission. Direct evaluation and replay requests continue to use their supplied clock. The generator does not send requests by itself.

## Files changed

| Area | Files |
| --- | --- |
| Cockpit | `agent/cockpit/index.html`, `agent/cockpit/cockpit.css`, `agent/cockpit/cockpit.js`, `agent/cockpit/icons.js` |
| Extraction and calendar | `agent/booking.py`, `agent/extraction.py`, `agent/advisor_store.py` |
| Manual demo and instructions | `demo/manual_thread.py`, `README.md` |
| Regression coverage | `agent/tests/test_dealership.py`, `agent/tests/test_demo_calendar.py`, `agent/tests/cockpit_browser.mjs` |
| Verification report | `ai-logs/13-cockpit-usability-and-dates.md` |

## Verification

| Check | Actual result |
| --- | --- |
| Complete agent and mock-tool suites | **231 passed in 10.94 s**, one existing Starlette TestClient/httpx deprecation warning. Includes a fresh manual payload through the actual FastAPI `/process` route with an isolated database and offline tools. |
| Focused scheduling regressions | **17 passed, 38 deselected in 0.69 s**. Includes tomorrow, day after tomorrow, this/next Friday, coming Monday, next week, January and December boundaries, the supplied local date near midnight, the original Hinglish example, alternatives and a payment deadline unrelated to scheduling. |
| Chrome browser suite | Passed at **320×700, 390×844, 768×1024 and 1440×900**. Covered sidebar toggle and reload, sidebar counts, Active/All/Completed/Needs attention membership, identification fields, review and handling changes across reload, reopening, sales evidence, attention explanations, offline retries, version conflicts and delayed reads. No unexpected console or network errors. |
| Running Compose application | Both images built and both services started with the existing named volume. After restarting the agent, all **63** advisor rows matched the pre-restart API results, including **2 reviewed** and **4 completed**. Landing page, cockpit and health endpoint each returned HTTP 200. |
| Existing manual records | Read-only browser checks found `MANUAL-TEST-001`, `-002` and `-003` in All requests and verified their identification fields against the API. Checksums over their messages, identifiers, booking, requested slot, workflow, version, evidence and activity matched before implementation and after the final restart. |
| Fresh manual generation | Ran the generator on all three local recordings. Each new payload had a fresh ID and matching latest-message and thread timestamps during execution at **21:48:45 +05:30 on December 9, 2026**. No extra ticket was added to the operating database. |
| Source checks | JavaScript syntax and Git whitespace checks passed. Official evaluation inputs, mock tools and results have no changes. |

Reproduction commands from the repository root:

```sh
env -u LLM_API_KEY -u LLM_PROVIDER -u LLM_MODEL -u GROQ_API_KEY -u GEMINI_API_KEY -u GOOGLE_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -B -m pytest --capture=sys -p no:cacheprovider -q agent/tests mock-tools/tests
.venv/bin/python -B -m pytest -q -p no:cacheprovider agent/tests/test_dealership.py -k 'relative_slot_inquiry or manual_1_date or non_scheduling_deadline'
node agent/tests/cockpit_browser.mjs
docker compose up -d --build
docker compose restart agent
node --check agent/cockpit/cockpit.js
git diff --check
```

An early Python run caught four failures across the two mocked providers when a customer mentioned an earlier time or day in a different sentence. Restricting reconciliation to the scheduling clause restored those cases. The first read-only browser probe verified the live data but hit a temporary Chrome profile cleanup race. A repeat with orderly Chrome shutdown exited successfully.

The follow-up UI pass verified the wordmark-to-button gap, collapsed logo, hover affordance on hover-capable screens, and status filtering from the page heading. Chrome passed at all four widths. The full offline suite passed again with 231 tests in 10.38 seconds and one existing warning.

## Limitations

Date reconciliation covers recognized scheduling expressions. Unsupported phrasing still depends on the extractor and consent checks. The provider regression simulates the observed bad model response without making a billed or live inference call. The supplied mock has a fixed inventory calendar, so a fresh real-time demo request can have a well-defined date and no available slot. Original text, opaque slot IDs and original manual recordings retain any explicit historical or future dates they contained. The responsive checks used Chrome viewport emulation.
