# Task 12 — Cockpit state synchronization

## Outcome

The advisor's queue, right-side panel and dashboard now render one server-confirmed SQLite snapshot. Booking review, booking confirmation and advisor handling status each have a separate meaning. Desktop and mobile Chrome tests exercised the same actions against FastAPI. A separate test restarted a Docker container and read back its records.

## Findings and changes

| Interaction | Previous behavior and cause | Current behavior |
| --- | --- | --- |
| Review booking | SQLite already stored the review flag. The booking button read it, while the queue and detail header displayed only the ticket's booking status. Reload could also return the advisor to a different filter or tab. | Review updates the versioned SQLite row. The queue row, detail header, Details tab and Booking tab distinguish booking status from review. An unconfirmed appointment can legitimately show both **Awaiting booking** and **Booking reviewed**. |
| Reprocess a reviewed request | The store compared JSON objects and did not include changes to customer or vehicle identity in the review decision. | The store compares booking status, slot and ticket references, requested date and window, customer ID, vehicle model and registration. A change clears review. Unrelated changes preserve review, as does JSON property reordering. Existing protection against older message activity still applies. |
| Complete and reopen | Completion already saved `resolved`. The default full-history queue kept the row visible, and there was no explicit Active queue. | Active is the default and includes New, In progress and Follow-up. Completion moves the request to Completed and removes it from Active. All requests includes its history. Reopening restores its active membership and any applicable awaiting or attention count. |
| Save and update the panel | The browser discarded the mutation response and reread counts, rows and detail through independent requests. A failed detail fetch could be swallowed before success was shown. Changing selection during those requests could show a stale panel. | A successful save returns the updated workspace. The browser applies that result to all panels together. If an action removes the current request from the view, the panel selects the next visible request or shows the empty state. The save confirmation identifies the customer whose record changed. |
| Errors and concurrent changes | A native status selector could display the pending choice. Failed reads replaced previously confirmed content. | During a save the selector shows the persisted value, and conflicting controls are unavailable. A failed save triggers a reread. A version conflict shows the newer state and asks the advisor to review before retrying. If the reread also fails, the last confirmed view remains with an error. A retry uses the latest confirmed version. |
| Navigation, search and refresh | The URL kept only the request ID. Filter state could be lost on refresh. Older reads could compete with the latest selection. | The URL preserves the confirmed view, filter, search, tab and selected request. Older request-only bookmarks use the full history. Later selections supersede earlier reads. Search still supports displayed request subjects and compact vehicle or phone numbers. |
| Dashboard metrics | The original counts were computed from records. Separate reads could make a correct count disagree with the visible queue. | Active, Completed, Needs attention, Awaiting booking and Sales opportunities come from the same snapshot as the visible list. Filter counts cover the queue before search. The list count is the actual number matching the selected filter and search. |

Awaiting booking counts unresolved requests whose ticket says `awaiting_customer`. Needs attention counts unresolved requests with a human-review flag, recorded escalation, angry customer or assigned follow-up. Sales opportunities includes recorded buying enquiries across active and completed requests. The Sales view displays the stored customer evidence.

## API and database

- `GET /api/advisor/summary?workspace=true` returns `summary`, `requests`, `matched` and `detail` in one SQLite read transaction. The optional parameters are `view`, `bucket`, `q` and `selected_id`. The server validates the available filters for each view.
- `PATCH /api/advisor/requests/{id}` accepts the existing action and integer version. With the same workspace parameters it performs the conditional update and reads the resulting workspace in one transaction. The response is returned after commit. A stale version yields HTTP 409 and a missing record yields 404. Clients omitting `workspace` retain the detail response.
- The existing table, row IDs, unique thread constraint, version column and Compose mount are used directly. No data migration was needed. Verification used fresh temporary databases populated from the existing captured development predictions. It did not access the operating dealership database or call any model or mock administration endpoint.

## Files

| Path | Change |
| --- | --- |
| `agent/advisor.py` | Validated workspace query options and responses for summary and mutations. |
| `agent/advisor_store.py` | Transactional projections, versioned update readback and field-based review invalidation. |
| `agent/advisor_workspace.py` | Shared queue membership, display labels, search and counts. |
| `agent/cockpit/cockpit.js` | Server-confirmed state rendering, navigation, action/error handling and independent review indicators. |
| `agent/cockpit/index.html`, `agent/cockpit/cockpit.css` | Accessible summary loading state, five summary cards and wrapping row badges. |
| `agent/tests/test_advisor.py` | Lifecycle, versioning, review invalidation, SQLite count comparisons and restart checks. |
| `agent/tests/cockpit_browser.mjs` | Repeatable offline Chrome workflow, failure, race and responsive-layout checks using Node's built-in WebSocket. |
| `agent/tests/check_container_restart.py` | Actual Docker restart with a temporary bind mount and checks on both pages and persisted records. |
| `README.md` | Documented the optional workspace response on both API routes. |
| `ai-logs/12-cockpit-state-synchronization.md` | This report. |

## Verification

Commands were run from the repository root.

```sh
env -u LLM_API_KEY -u LLM_PROVIDER -u LLM_MODEL -u GROQ_API_KEY -u GEMINI_API_KEY -u GOOGLE_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -B -m pytest --capture=sys -p no:cacheprovider -q agent/tests mock-tools/tests
node agent/tests/cockpit_browser.mjs
docker compose --env-file /dev/null -p trackaroo12-check build agent
python3 -B agent/tests/check_container_restart.py
node --check agent/cockpit/cockpit.js
git diff --check
```

| Check | Actual result |
| --- | --- |
| Full Python suite | **211 passed** in 6.25 s. One existing Starlette TestClient/httpx deprecation warning. A regression independently aggregated raw SQLite tickets and handling statuses using SQL and compared every numeric summary metric. |
| Real browser | Google Chrome 158.0.8127.107 passed at **1440 × 900** and **390 × 844**. Starting at the landing page, its CTA opened the cockpit. At each width a real awaiting request was selected and reviewed, reloaded, moved to In progress, assigned follow-up, completed, found in Completed and All requests, and returned to Active. Tests checked the row, panel, status selector and counts against the API. |
| Browser failures and races | An offline mutation and failed reread retained the persisted status, showed an error and allowed retry. A competing client triggered a real 409 and the browser displayed the competing update before successfully retrying. Releasing an older selection response after a newer one left the correct request selected. Sales evidence, the attention view and an empty search also passed. No unexpected console or network errors. |
| Docker build | Built `trackaroo12-check-agent`, image `sha256:cc237aa7a719e2dbdf86e8e7c840539b95a9114a92e70c563740a7a3e9a22099`. Compose used its default builder and emitted a warning that buildx was unavailable. |
| Docker restart | Both `/` and `/app` returned HTTP 200 before and after restart. All **60 records** survived. D029 retained identical detail including messages, ticket and references, review flag, `resolved` handling status and version **3**. Its booking status remained `awaiting_customer`. The summary also matched exactly. Only the test container and temporary storage were cleaned up. |
| Static checks | JavaScript syntax check and Git whitespace check passed. |

## Remaining limitations

Other open browser tabs receive external changes on their next read, manual refresh or conflicting save. The cockpit does not push updates to idle tabs. The workspace reads request summaries for the full database and returns all matching rows. This was exercised with the 60 captured development requests; larger dealership histories may need pagination. Mobile verification used Chrome's narrow viewport on desktop. The Docker check ran an isolated image rather than deploying into the existing dealership stack.
