# Trackaroo product landing page

From the starter-kit root, run `docker compose up --build`. The [product page](http://localhost:8000/) introduces the service desk and links directly to [the working cockpit](http://localhost:8000/app).

## Design and implementation

The hero pairs the product headline with the actual request queue and a readable excerpt from D026’s WhatsApp conversation. The problem-and-solution section follows D027, where a parts-status question and an exchange enquiry appear in the same thread. Both the quote and the sales classification come from the development data. The features and three-step workflow follow the implemented extraction, booking, review and advisor actions.

The page shares the cockpit’s colour tokens and three-stripe mark. A dark green hero and restrained lane markings frame the product image. On small screens the navigation moves to its own row and the preview follows the headline. The page uses semantic HTML, native links and a keyboard-operable radio group to switch screenshots. All content, icons and styles are served locally. The landing page uses no JavaScript, external font service, advisor API request or model call.

The gallery contains the original Task 08 queue and sales screenshots in lossless WebP. Pixel comparison against the source PNG files passed for both images. Combined size fell from 308,788 to 172,068 bytes (44.3%). The hero image loads eagerly and the gallery images use lazy loading and explicit dimensions. Both screenshots have a full-size link.

## Files created and modified

| Files | Change |
|---|---|
| `agent/landing/index.html`, `agent/landing/site.css`, `agent/landing/mark.svg` | Created the public page, responsive layout and favicon. |
| `agent/landing/queue.webp`, `agent/landing/sales.webp` | Created optimized copies of the genuine cockpit screenshots. |
| `agent/cockpit/brand.css` | Extracted the existing shared palette and logo geometry. |
| `agent/cockpit/cockpit.css`, `agent/cockpit/index.html` | Moved shared declarations to the brand stylesheet and loaded it in the cockpit. |
| `agent/api.py` | Served the public page at the root, mounted its assets, and handled the browser’s default favicon request. |
| `agent/Dockerfile`, `agent/Dockerfile.dockerignore` | Included the public assets in the agent image. |
| `agent/tests/test_landing.py` | Added route, link-target, favicon and asset regression coverage. |
| `ai-logs/09-landing-desktop.png`, `ai-logs/09-landing-mobile.png`, `ai-logs/09-landing-page.md` | Captured browser evidence and documented the milestone. |

## Verification

| Check | Actual result |
|---|---|
| Automated suites | **208 passed in 6.35 s**, including the previous 207 tests. One existing Starlette TestClient deprecation warning. |
| Browser navigation | Chrome 158 followed all 16 landing-page links, including each Service Desk CTA, all page anchors, both full-size screenshots and the home links. |
| Cockpit | Opening the CTAs loaded 60 original requests from an isolated database. The sales view loaded 10 opportunity rows with exact evidence. |
| Gallery | Mouse selection displayed the sales screenshot. Keyboard arrow navigation returned to the queue screenshot. |
| Responsive layout | Checked 320, 390, 730, 768, 1024 and 1440 CSS pixels. All six fit the viewport and kept the header and hero links visible. |
| Browser errors | Zero console errors or uncaught JavaScript exceptions during the final navigation run. Earlier checks found a narrow header overflow and a default favicon 404. Both passed after correction. |
| Docker | The Compose agent image built successfully. A network-disabled container served both pages, the shared brand CSS, both preview images, the landing stylesheet and favicon, and loaded the 60-request cockpit. |
| Evaluation artifact | The SHA-256 of `results.json` before and after implementation was `740e37e8df59959e64c0e52168a16087fdd12082152a9d3038ab9944df5643d8`. |

Commands run from the starter-kit root included:

```sh
env -u LLM_API_KEY -u LLM_PROVIDER -u LLM_MODEL -u GROQ_API_KEY -u GEMINI_API_KEY -u GOOGLE_API_KEY PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -B -m pytest --capture=sys -p no:cacheprovider -q agent/tests mock-tools/tests
docker compose --env-file /dev/null -p trackaroo09-check build agent
sha256sum results.json
git diff --check
```

Browser checks used a temporary Uvicorn instance, SQLite database and Chrome profile. Screenshot evidence shows the initial viewport at [1440 × 900](09-landing-desktop.png) and [390 × 844](09-landing-mobile.png).

## Known limitations

The preview records a specific development run. Its figures and conversations stay fixed as the live queue changes. The Service Desk links open the current workspace. Verification covered local Chrome and the built container. A public deployment and cross-browser device testing were outside this milestone.

## Original task prompt

````text
# Task 09: Build Trackaroo Product Landing Page

Read the assignment brief and previous implementation logs, especially:
- `ai-logs/01-repository-audit.md`
- `ai-logs/08-service-advisor-cockpit.md`

Build a polished product landing page at `/` for Trackaroo, an AI-powered automotive dealership operations platform.

## 1. Product positioning

Trackaroo helps automotive dealerships manage customer conversations and service operations.

It can:
- Understand Hindi, Hinglish and English customer messages.
- Convert conversations into structured service requests.
- Assist with service appointment booking.
- Identify complaints and cases requiring human attention.
- Detect potential vehicle purchase and exchange opportunities.
- Give service advisors a clear operational cockpit.

Do not invent product capabilities that are not implemented.

## 2. Landing page sections

### Hero
- Strong headline.
- Concise supporting description.
- Primary CTA: Open Service Desk.
- Secondary CTA: Explore Features.
- Attractive product visual based on the actual cockpit.

### Problem and solution
Explain how dealerships deal with high volumes of WhatsApp/SMS messages and how Trackaroo organizes them.

### Features
Present the actual implemented capabilities:
- Multilingual conversation understanding.
- Automatic service request extraction.
- Booking assistance.
- Complaint and safety escalation.
- Sales opportunity detection.
- Advisor cockpit.

### How it works
Show a simple three- or four-step workflow from customer message to advisor action.

### Product preview
Use the actual cockpit UI or a genuine screenshot.
Do not fabricate dashboard metrics or customer information.

### Final CTA
Make the primary CTA open `/app`.

### Footer
Include product name, concise description and relevant navigation links.

## 3. Visual direction

- Premium B2B SaaS appearance.
- Modern typography.
- Strong visual hierarchy.
- Restrained color palette.
- Clean spacing.
- Professional automotive technology aesthetic.
- Subtle animations only when useful.
- Responsive desktop and mobile layouts.

Avoid generic template appearance, excessive gradients, meaningless statistics and fake testimonials.

## 4. Technical requirements

- Preserve the existing cockpit at `/app`.
- Landing page must be served at `/`.
- Use the existing frontend stack.
- Reuse existing design tokens and components where appropriate.
- Optimize images and loading performance.
- Ensure all links and buttons work.
- Avoid adding unnecessary dependencies.

## 5. Verification

Test:
- `/` loads correctly.
- `/app` remains functional.
- All CTA links work.
- Navigation works.
- Responsive layouts work.
- No console errors.
- Docker build succeeds.
- Existing automated tests still pass.

## 6. Documentation

Create `ai-logs/09-landing-page.md` containing:
- This exact prompt.
- Files created and modified.
- Design decisions.
- Actual verification results.
- Known limitations.

Do not modify the agent's evaluation results.

Stop after implementation and report the results.
````
