# Service advisor cockpit

Start the assignment from the starter-kit root with `docker compose up --build` and open [the cockpit](http://localhost:8000/app). A fresh assignment database opens with 60 previously processed conversations. The first-run totals measured in the packaged agent were 19 needing attention, 18 awaiting booking and 10 sales opportunities. These groups can overlap. All 60 start as new advisor work because the historical run captured no advisor actions.

## Design and workflow

The queue and selected conversation share one laptop workspace. Each row shows the customer, vehicle, request summary, priority, booking status and last message time. The queue can be searched by name, number, registration or reference. Needs attention and Sales opportunities have dedicated views. The sales filter covers all four purchase categories and shows the customer's exact evidence. The smaller-screen layout stacks the queue above the selected conversation.

The detail area separates messages, customer details, booking information and sales evidence. Messages preserve their original language, identify the sender and channel, display India-local dates and times, and mark the latest customer turn. The bottom action bar remains accessible while reading. “Assign follow-up” places the request in the shared advisor follow-up queue. “Mark resolved” completes the advisor's work. The handling menu can reopen a request. The Booking section records an explicit review, including when no appointment has been confirmed.

The interface uses local HTML, CSS and JavaScript modules served by FastAPI. The repository had no frontend framework or asset pipeline. Shared rendering functions cover badges, customer identity, message bubbles, detail fields and load states. Sidebar navigation, status cards and badges use a common colour and spacing system. No external script, font, icon service or additional runtime package is needed.

## Data and API

The previous application returned a validated ticket from `POST /process`; the mock held its operational records in memory. The new SQLite store writes the original conversation, validated ticket and resolved customer name before the route returns success. The name comes from the same uniquely matched lookup row used during processing. An unknown identity displays an available contact number or an unconfirmed field. Historical names are joined by the captured customer ID to the supplied customer directory. Gold labels are not used.

A unique thread ID and atomic upsert retain one current record per conversation. The store orders activity by normalized message time. Reprocessing preserves the advisor's handling status, rejects snapshots with earlier last activity and clears the booking-review flag when the booking or requested slot changes. A revision check protects simultaneous advisor updates. WAL mode and a Compose named volume provide durable local storage.

A transactional, one-time history import reads the verified Task 06 prediction capture and original input messages. Startup and advisor reads perform no model inference or dealership tool calls. Historical bookings describe the evaluated run. The importer does not recreate appointments in the currently running mock. For an empty initial queue, set `ADVISOR_IMPORT_HISTORY=0` before first startup with an empty database. Local runs default to `var/advisor.sqlite3`; `ADVISOR_DB_PATH` selects a different local file. Compose mounts `advisor-data` at `/data`.

| Method and path | Behaviour |
|---|---|
| GET /app | Advisor workspace |
| GET /api/advisor/summary | Counts from stored requests and dealership names |
| GET /api/advisor/requests | Request summaries, latest activity first |
| GET /api/advisor/requests/{id} | Selected request, chronological messages and original sales quotes |
| PATCH /api/advisor/requests/{id} | Accepts a strict positive integer `version` and an allowed `action`. Returns the updated detail. |

Supported actions are `new`, `in_progress`, `follow_up`, `resolved` and `review_booking`. Unknown requests return 404, stale revisions return 409, and invalid or extra fields return 422. Staff workflow fields stay outside the supplied ticket schema. Cockpit responses contain no provider configuration or credentials.

## Files created and modified

| Files | Change |
|---|---|
| `agent/advisor_store.py`, `agent/advisor.py` | Created SQLite persistence, historical import, advisor actions and read endpoints |
| `agent/cockpit/index.html`, `cockpit.css`, `cockpit.js`, `icons.js` | Created the laptop and mobile workspace, shared components and local assets |
| `agent/api.py`, `agent/config.py` | Connected application startup, static serving, validation and storage |
| `agent/customers.py`, `agent/dealership.py`, `agent/orchestration.py` | Carried the confirmed lookup name through the existing processing path |
| `docker-compose.yml`, `agent/Dockerfile`, `agent/Dockerfile.dockerignore`, `.gitignore` | Packaged the assets and historical inputs, mounted the database volume and excluded local runtime data |
| `agent/tests/test_advisor.py`, `agent/tests/conftest.py` | Added API and persistence checks and isolated each test's database |
| `ai-logs/08-service-advisor-cockpit.md`, `08-cockpit-queue.png`, `08-cockpit-sales.png` | Milestone log and browser evidence |

## Verification

```sh
env -u LLM_API_KEY -u LLM_PROVIDER -u LLM_MODEL -u GROQ_API_KEY -u GEMINI_API_KEY -u GOOGLE_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -B -m pytest --capture=sys -p no:cacheprovider -q agent/tests mock-tools/tests
docker compose --env-file /dev/null -p trackaroo08-check build agent
```

- **Automated tests:** 207 passed in 6.00 seconds, including the previous 203. The existing Starlette TestClient deprecation warning appeared once. Tests exercised successful processing, duplicate submission, restart persistence, stale edits, review invalidation, customer matching, booking details, validated updates and an empty database.
- **Browser:** Headless Chrome 158 used two isolated Uvicorn instances, one populated from the capture and one empty. At 1440 × 900, it loaded 60 real queue rows, compared displayed message text and order against D026, checked customer and vehicle data, and checked D001's confirmed slot. It marked the booking reviewed, assigned follow-up, reloaded, changed handling status and resolved the request. It verified the Completed filter and registration search. In Sales opportunities it loaded 10 positive records and compared the displayed D027 quote to the stored evidence. It exercised the four attention explanations and verified a 390-pixel viewport without horizontal overflow. Blocking the advisor API produced an error; restoring access and refreshing reloaded the requests. The empty database displayed zero and an empty queue. Browser actions affected only temporary test databases.
- **Container:** The isolated Compose build succeeded. A disposable agent container with networking disabled and SQLite on tmpfs served the cockpit and JavaScript and returned the measured summary from its packaged history. This milestone exercised local deployment only.

![Request queue with original customer and dealership messages](08-cockpit-queue.png)

![Sales opportunity and the exact customer quote](08-cockpit-sales.png)

## Known limitations

The cockpit assumes trusted dealership-network access. Authentication, individual staff accounts and named assignment are outside this implementation. Follow-up belongs to a shared queue. Refresh retrieves changes made by other advisors, and stale actions prompt a reload. The list loads summaries for the current database into the browser; larger deployments would need server-side pagination. The supplied mock has its own independent lifecycle, and the cockpit reports the last processed booking result. Unconfirmed vehicles, missed leads and other extraction errors from the captured evaluation remain visible.

## Original task prompt

````text
# Task 08: Build the Trackaroo Service Advisor Cockpit

Read the assignment brief, all previous milestone logs, and inspect the current repository before implementation.

The goal is to build a polished, production-quality service advisor cockpit at `/app`.

The target user is a non-technical dealership service advisor working on a laptop in a tier-2/tier-3 Indian city.

## 1. Design principles

- Simple, professional, readable interface.
- Plain business language, not developer terminology.
- Clear visual hierarchy.
- Obvious next actions.
- Minimal unnecessary charts.
- Responsive laptop-first layout.
- Excellent empty, loading and error states.
- Use a consistent design system.

Avoid technical terms such as intent, LLM, token usage, injection detection and escalation recall in the advisor-facing interface.

## 2. Main cockpit layout

Create:

### A. Request queue
Display real processed customer requests with:
- Customer name.
- Vehicle model and registration.
- Short issue summary.
- Urgency.
- Booking status.
- Last activity.
- Human attention indicator.

Provide practical filters:
- All requests.
- New.
- Awaiting booking.
- Needs attention.
- Completed.

### B. Conversation panel

Show the actual WhatsApp/SMS messages:
- Chronological ordering.
- Customer/dealer distinction.
- Channel indicators.
- Readable timestamps.
- Clear display of the latest customer message.

### C. Customer details panel

Show:
- Customer identity.
- Vehicle information.
- Issue category.
- Urgency.
- Requested service date/window.
- Booking status.
- Ticket status.

### D. Next actions

Implement meaningful actions:
- Mark resolved.
- Assign for human follow-up.
- Update handling status.
- Review booking information.

Every action must persist through the backend.

Do not implement fake call, WhatsApp or booking buttons that have no working behavior.

### E. Sales opportunities

Create a separate view for:
- New vehicle interest.
- Exchange interest.
- Accessories.
- Extended warranty.

Display the exact customer evidence that triggered the lead.

### F. Needs attention

Clearly highlight:
- Angry customers.
- Legal threats.
- Safety risks.
- Cases where the agent needs human review.

Use understandable labels and explain why attention is needed.

## 3. Backend data integration

Inspect the current backend and identify how processed conversations and tickets are stored.

If persistence is missing, implement a lightweight durable database suitable for this assignment.

Requirements:
- Store the original conversation and resulting ticket.
- Preserve one record per thread.
- Do not duplicate records when the same thread is processed again.
- Keep processing and advisor workflow statuses distinct.
- Expose API endpoints for dashboard summary, ticket list, ticket detail and advisor actions.
- Validate all incoming updates.
- Never expose API keys or internal secrets.

Do not call mock `/admin/*` endpoints.

Do not use hardcoded customer data or fake dashboard counts.

## 4. UI requirements

- Use the existing frontend stack where practical.
- Use reusable components.
- Consistent spacing, typography, colors and badges.
- Use plain English labels.
- Design for a service advisor who may not be technically experienced.
- Include realistic empty states when no tickets exist.
- Ensure the interface works with actual API responses.

The UI should look like a real dealership operations product, not a generic admin template.

## 5. Testing

Verify:
- Real ticket list loads.
- Selecting a request displays the correct conversation.
- Customer and vehicle information is accurate.
- Booking status is correct.
- Sales evidence is displayed.
- Escalation reasons are understandable.
- Advisor actions persist after refreshing.
- Empty state works.
- API errors are handled.
- Existing agent and mock-tool tests still pass.

## 6. Documentation

Create `ai-logs/08-service-advisor-cockpit.md`.

Include:
- This exact prompt.
- Architecture and design decisions.
- Files created and modified.
- Database and API changes.
- Screenshots or evidence of the finished cockpit.
- Actual test results.
- Known limitations.

Do not build the landing page in this task.

Stop after implementation and report the results.
````
