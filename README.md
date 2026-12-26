# MoveWell — Moving Coordinator

The project in `D:\Projects\Moving Coordinator Agent` includes private moves, local AI planning, a task dashboard, provider search, a direct contact and booking tracker, [train/flight search and ticket tracking](docs/TRAVEL-BOOKING-OPTIONS.md), and optional Google Calendar sync for confirmed appointments. Flight search uses Kiwi's public MCP endpoint until a project-owner SerpApi key is configured; then it uses SerpApi and shows airline booking handoffs before other sellers. Train search requires a project-owner RailCore key. The older quote-request and private reply features remain available for existing records.

**Current guides:** [Week 11 — review changed plans](docs/PHASE-11-GUIDE.md), [Week 9 — booking handoff](docs/PHASE-9-GUIDE.md), [Week 10 — Google Calendar setup](docs/PHASE-10-GUIDE.md), [Phase 4 — dashboard and estimates](docs/PHASE-4-GUIDE.md), and [Phase 5 — provider search](docs/PHASE-5-GUIDE.md). Earlier guides: [Phase 1](docs/PHASE-1-SETUP.md), [Phase 2](docs/PHASE-2-WALKTHROUGH.md), [Phase 3 — local AI planning](docs/PHASE-3-GUIDE.md). See the saved [roadmap](docs/ROADMAP.md) and [verification](docs/VERIFICATION.md).

The main path is explained in [Find and book moving services](docs/BOOKING-GUIDE.md). Google search starts from the move's origin, with an editable search area. Saved Google results use their business name as the initial label; you may rename it. Older [request](docs/PHASE-6-GUIDE.md) and [reply](docs/PHASE-7-GUIDE.md) screens remain only for existing data.

## Quick start on this machine

Open Docker Desktop. For hosted AI, set `OPENROUTER_API_KEY` and `AI_PROVIDER=openrouter` in `.env`. Alternatively set `AI_PROVIDER=ollama` and open Ollama. Then run in PowerShell:

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
docker compose up -d --wait
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Open http://127.0.0.1:8000/, sign in, open a move and select **Generate plan**. Review the preview and save it. Your existing PostgreSQL data is retained by the explicit Compose project name.

The move page shows the next unblocked action, budget estimates, confirmed provider/ticket costs, and timeline filters. Edit a task to add an optional cost estimate. **Services** opens manual provider entry and Google search. Manual providers work immediately. Google search needs `GOOGLE_PLACES_API_KEY` in `.env`; Phase 5 documents its setup. The saved moving date becomes an all-day appointment automatically. Confirm a provider and enter its time, or record a confirmed ticket with departure and arrival times, to add timed appointments. Google Calendar sync requires the one-time owner setup in the week 10 guide.

## Stack and planning behavior

Python 3.13, Django 5.2 LTS, PostgreSQL 17, Pydantic 2, Django templates, locally bundled Bootstrap/HTMX, and Ollama with the installed `qwen3.5:0.8b` model. Exact Python dependencies are in `requirements.lock`.

Rules select core tasks and calculate relative dates/dependencies. AI tailors instructions and proposes additional tasks grounded in access notes, using the selected services, home size and budget. Choose hosted OpenRouter (`google/gemma-4-31b-it:free`) or local Ollama. Hosted AI requires the owner's key; paid models and paid routing are blocked. A labelled built-in checklist is available if the model is unavailable or returns invalid data.

Generating only creates a preview. Saving adds missing tasks and updates untouched planned tasks. Your edits, status changes, archived tasks and custom tasks are preserved. Out-of-date previews are rejected; repeat saves do not duplicate tasks. Prerequisites must be completed or archived before a task can be completed.

## Code map

- `moves/planning.py`: typed schemas, checklist rules, local AI adapter, preview validation and atomic plan saving.
- `moves/task_views.py`: owner-scoped preview and task operations, HTMX responses.
- `moves/dashboard.py`: next-action selection, timeline filtering and currency-aware estimate totals.
- `moves/places.py`: bounded server-side Google Places API (New) search/details adapter.
- `moves/provider_forms.py`, `moves/provider_views.py`: manual providers, Google shortlist IDs, live details, edit/archive/restore.
- `moves/appointments.py`, `moves/calendar_views.py`, `moves/calendar_api.py`: booking appointments, OAuth and idempotent Google Calendar event sync.
- `moves/replanning.py`, `moves/replan_views.py`: reviewable task-date revisions, timing/cost checks and local AI explanation.
- `moves/forms.py`: move/task validation and dependency-cycle checks.
- `moves/models.py`, `moves/migrations/`: Move, Task, PlanDraft and Appointment schema.
- `moves/tests.py`, `moves/test_planning.py`, `moves/test_calendar.py`: regression tests (no real model or Google account required).
- `moves/test_dashboard_providers.py`: dashboard math, filters, provider authorization and Google API response tests.
- `moves/browser_checks.py`, `scripts/browser-check.cjs`: optional real Chrome acceptance test using an isolated test database and local model.
- `moves/management/commands/check_local_ai.py`: fictional-data diagnostic for the real model.
- `templates/moves/`, `static/`: UI, locally bundled assets and progress indicator.

## Checks

```powershell
& .\.venv\Scripts\python.exe manage.py test
& .\.venv\Scripts\python.exe manage.py check
& .\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
& .\.venv\Scripts\python.exe -u manage.py check_local_ai
```

The test database is separate from your saved moves. The model diagnostic saves no records. The optional browser test and model setup are explained in Phase 3.

## Scope

The app opens a provider's Maps listing or website so the user can complete a booking with that business, then records the user's booking progress, reference, time, and agreed price. It does not submit bookings or payments to external businesses. Gmail integration was removed. Task statuses are user-recorded progress, not proof of an external booking. The budget shows estimates separately from confirmed provider prices and recorded ticket payments. Appointments are available to the move owner; confirmed appointments can sync to that user's primary Google Calendar after OAuth setup.

Google business details are displayed live, while only place IDs, service/source and your own labels/notes are retained. Manual names and contact links are stored directly. Loading saved live details is an explicit action and uses API quota; merely viewing the shortlist makes no Google request. See Phase 5 for the storage rationale and required attribution.

For a free hosted pilot, follow [Render deployment and manual setup](docs/RENDER-FREE-DEPLOYMENT.md). `render.yaml`, `config/production.py` and `requirements-production.lock` configure Gunicorn, static files, HTTPS, external PostgreSQL and hosted AI. Private uploads require external storage and are disabled by default in production. The guide covers backups, OAuth and remaining public-release work. Third-party asset notices are in `static/licenses/`.
