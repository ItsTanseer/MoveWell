# MoveWell

**A moving plan that stays useful when plans change.** MoveWell turns your move details into an editable checklist, helps you find and contact services, keeps travel and booking records together, and shows what needs attention next.

[Try the live app](https://movewell-wadd.onrender.com/)

MoveWell is a Django project built for people coordinating a real move. It helps with the work around a booking; the user completes purchases and provider bookings on the relevant website or with the business.

## What you can do

- **Plan your move.** Enter the date, addresses, home size, budget, services and access notes. Generate a preview before saving an editable checklist with due dates and prerequisites. AI can suggest extra steps grounded in your notes; if it fails, the standard checklist appears automatically.
- **Keep track of progress and cost.** See the next action, overdue tasks, estimated costs and recorded booking costs on the dashboard. Your custom tasks and edits survive plan refreshes.
- **Find moving services.** Search for movers, cleaners, transport, packing help, storage and furniture assembly, or add a business manually. The search area starts from your current address and can be changed. Pin selection is available for move addresses and service search areas.
- **Plan travel.** Compare train and flight results, open booking handoffs, and record confirmed tickets. Train search uses RailCore; flight search uses SerpApi when configured or the Kiwi search path otherwise.
- **Record bookings and dates.** Save a provider's confirmation, time and agreed price. The moving date appears in the app calendar; confirmed appointments and ticket times can sync to Google Calendar after the user connects it.
- **Review changes.** When a moving date or booking changes, see a proposed plan update with timing, dependency and cost checks before applying it.

### What MoveWell does not do

MoveWell does not buy tickets, pay providers, or make a booking on your behalf. A **Confirmed** status means the user recorded a confirmation. Prices and availability from external search services must be checked on the booking site. Older quote-request and reply screens remain for existing records; the current flow focuses on direct contact and booking.

## Run locally

You need Python 3.13 and either Docker Desktop for PostgreSQL or a local SQLite database. These examples use PowerShell.

```powershell
git clone <your-repository-url>
Set-Location <your-repository-folder>
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
Copy-Item .env.example .env
```

For PostgreSQL, start Docker and run:

```powershell
docker compose up -d --wait
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

For a quick SQLite setup, skip Docker and run:

```powershell
$env:USE_SQLITE = '1'
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) and create an account. Each account sees only its own moves. You can try planning without a model; MoveWell will show the standard checklist when AI is unavailable.

### AI options

The default local setting is `AI_PROVIDER=ollama`. Start Ollama and install the model named by `OLLAMA_MODEL` in `.env` to use local AI suggestions. For hosted AI, set `AI_PROVIDER=openrouter` and `OPENROUTER_API_KEY` in `.env`. The hosted adapter is limited to `google/gemma-4-31b-it:free`, with paid routing blocked and request limits in the app. Free model availability and quotas can still change. The built-in checklist works when AI is unavailable.

## Optional integrations

Add credentials to your local `.env`, or to the web service's environment when deployed. **Users do not need their own API keys.**

| Setting | Enables |
| --- | --- |
| `GOOGLE_PLACES_API_KEY` | Google business search and live provider contact details |
| `RAILCORE_KEY` | Live Indian train search |
| `SERPAPI_API_KEY` | SerpApi flight search; without it, the app uses its Kiwi search path |
| `GOOGLE_CALENDAR_CLIENT_ID`, `GOOGLE_CALENDAR_CLIENT_SECRET`, `GOOGLE_CALENDAR_REDIRECT_URI` | User-authorized Google Calendar sync |

The map-pin picker uses Leaflet, OpenStreetMap tiles and a limited reverse address lookup. It needs no map API key. Search providers and Google Calendar have their own quotas, terms and setup requirements. Google Calendar also needs an OAuth redirect URI matching the deployed domain.

## Deploy

The repository includes a [Render Blueprint](render.yaml) and [production settings](config/production.py). For a free pilot, connect this repository to a Render **Free** Blueprint, create an external PostgreSQL database such as Neon, and enter `DATABASE_URL`, `OPENROUTER_API_KEY` and a strong `SECRET_KEY` when prompted. Render generates `CALENDAR_TOKEN_KEY`. The deployment uses OpenRouter's free model and does not require an Ollama server. Add optional service keys through Render's Environment page. For Google Calendar, set `GOOGLE_CALENDAR_REDIRECT_URI` to `https://YOUR-HOST/calendar/google/callback/` and register that exact URL with your Google OAuth client.

Production keeps database records on external PostgreSQL. Set up off-server database backups. File uploads need a private external storage bucket and are disabled until one is configured. Self-service password recovery and account deletion are still public-release work, so this setup is intended for a small pilot.

Never commit `.env`, API keys, database connection strings, private files or backups. The project's `.gitignore` excludes common local copies.

## Project layout

| Path | Purpose |
| --- | --- |
| `moves/` | Models, forms, planning, provider and travel search, booking, calendar and replanning logic |
| `templates/`, `static/` | Django pages, styles, scripts and local assets |
| `config/` | Django settings, routes and production configuration |
| `render.yaml`, `compose.yaml` | Hosted and local PostgreSQL setup |

Run the checks with:

```powershell
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

Tests use an isolated database and mocked external services. Third-party asset notices are in [`static/licenses/`](static/licenses/). The [privacy page](templates/privacy.html) describes data sent to connected services.
