# Deploy MoveWell without paid compute

This configuration targets a small free pilot: Render Free web service, an external free PostgreSQL database such as Neon, and OpenRouter's exact `google/gemma-4-31b-it:free` model. It does not create paid resources. Free quotas and availability still apply; it is not an unlimited hosting arrangement.

## 1. Prepare your repository

To try hosted AI locally first, open `.env`, fill `OPENROUTER_API_KEY` with your key, and keep `AI_PROVIDER=openrouter` and `OPENROUTER_MODEL=google/gemma-4-31b-it:free`. Restart Django. The key placeholder is currently blank. Keep the key server-side; users do not need their own key. To return to local AI, set `AI_PROVIDER=ollama` and start Ollama.

Create a private GitHub repository and upload this project. Exclude `.env`, `.venv`, `db.sqlite3`, `private_media`, `work`, `backups`, and `staticfiles` (already listed in `.gitignore`). Never upload API keys or database backups. If using GitHub's upload interface, exclusions are not automatic: select files carefully.

The build uses `requirements-production.lock`. Render starts Gunicorn with one worker and four threads. No Docker, custom domain, or Ollama service is needed.

## 2. Create your free database

Create a Neon account and a project on its **Free** plan. In its connection dialog, copy the PostgreSQL connection string with `sslmode=require`. Keep the URL private: it contains the database password. Do not use Render's time-limited free database for long-term storage.

## 3. Create the Render service

In Render, choose **New → Blueprint**, connect your GitHub repository, and select `render.yaml`. Confirm the web service's plan is **Free**. The blueprint deliberately creates no paid database, disk, worker or cron service.

Supply the requested environment values:

| Name | Value |
|---|---|
| `DATABASE_URL` | The Neon connection string |
| `OPENROUTER_API_KEY` | Your existing OpenRouter key |
| `SECRET_KEY` | A new random secret of at least 50 characters |

Generate a secret locally with `.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64))"` and paste it into Render, not the repository. Render generates `CALENDAR_TOKEN_KEY`; keep it stable and save a secure copy. It protects saved Calendar credentials.

The blueprint selects `config.production`, OpenRouter, and a 40-request daily AI budget shared by all users. Failed requests count too. Each user can request up to five plan/replan generations per day. There are no automatic retries or paid fallbacks. Other apps using the same OpenRouter account may consume its quota first.

Deploy. The build collects CSS, fonts, images and scripts; startup runs database migrations. Render's hostname is automatically allowed and HTTPS settings are enabled. Open the assigned `https://...onrender.com` address and register an account.

For a custom domain later, set `ALLOWED_HOSTS` to comma-separated hostnames (without `https://`), including the Render hostname. Never use `*`.

## 4. Connect optional features

Add existing `GOOGLE_PLACES_API_KEY`, `SERPAPI_API_KEY`, and `RAILCORE_KEY` through Render's Environment page. These providers have separate quotas/billing: deploying free does not make their APIs unlimited or free. Keep paid billing/automatic top-ups disabled where possible and configure provider-side quotas. If a feature cannot meet your zero-cost requirement, leave its key unset; manual providers and ticket records remain usable.

The map-pin controls on the New/Edit move and provider-search forms use Leaflet and OpenStreetMap tiles. They need no map API key. Choosing a pin fills the address through a limited, cached OpenStreetMap Nominatim reverse lookup and saves the coordinates. Check the suggested address before saving; if lookup fails, the form keeps a typed address or fills coordinates. Keep OpenStreetMap attribution visible, respect the [tile usage policy](https://operations.osmfoundation.org/policies/tiles/) and [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/), and move to dedicated providers if traffic grows.

For Google Calendar, add `GOOGLE_CALENDAR_CLIENT_ID` and `GOOGLE_CALENDAR_CLIENT_SECRET`. Set the OAuth client's authorized redirect URI in Google Cloud to `https://YOUR-HOST/calendar/google/callback/`. Set the same URL as `GOOGLE_CALENDAR_REDIRECT_URI` on Render. Test with an approved test user first; public access depends on your Google consent/verification configuration. Do not copy localhost callback URLs to production.

## 5. Private uploads

The default free deployment disables PDF/image uploads and accepts pasted replies. Existing local files are not automatically migrated. This prevents silently storing files on Render's temporary disk.

To retain uploads, connect a **private** S3-compatible bucket on a provider's verified free allowance. Set `UPLOAD_BUCKET`, `UPLOAD_ENDPOINT` (HTTPS), `UPLOAD_ACCESS_KEY`, `UPLOAD_SECRET_KEY`, and `UPLOAD_REGION`. Do not enable public bucket access. Use credentials limited to that bucket. Downloads still pass through MoveWell's account/move ownership checks. Test upload, download, cross-account denial, and retrieval after redeploying before relying on it. No storage account is created by this repository.

## 6. Existing data and backups

Deployment initially creates an empty database. Existing laptop records are not transferred automatically. Before migrating data, keep the local database and private files backed up.

For a small database, create a portable data export locally with:

```powershell
New-Item -ItemType Directory -Force backups
.\.venv\Scripts\python.exe manage.py dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.permission --exclude sessions --exclude moves.usagecounter --output backups/movewell.json
```

This contains sensitive account data. Keep it encrypted or in protected storage and never commit it. To import into the **empty** deployed database, install the production requirements locally, set the production environment values and `DJANGO_SETTINGS_MODULE=config.production` in a temporary terminal, then run `manage.py migrate` and `manage.py loaddata backups/movewell.json`. Use the same `CALENDAR_TOKEN_KEY` if migrating encrypted Calendar connections, or have users reconnect instead. Copy uploaded files separately to the private storage backend before enabling their downloads.

For ongoing backups, run PostgreSQL `pg_dump` against the production database from your computer, using a protected PostgreSQL password file rather than a password in command history. Use the database provider's documented connection details and a compatible PostgreSQL client version. Keep dated copies off Render; back up private files separately. Set a local scheduled task for daily backups while your computer is on. Free hosting does not provide an always-running free backup computer. Test restoring into a separate disposable database before launch; do not test restore on live data.

## 7. Verify the deployment

1. Register two test accounts and ensure each sees only its own moves.
2. Generate one AI plan with multiple access requirements. Verify OpenRouter's activity shows the expected free model and zero cost. Review every task before saving.
3. Confirm a second save does not duplicate tasks and refresh preserves manual edits.
4. Test search, provider confirmation, ticket records and Calendar sync where configured.
5. Redeploy and confirm records survive. Test private uploads if enabled.
6. From a local terminal with production environment values, run `manage.py check --deploy`.
7. Test a backup restore, account recovery through an administrator, and data deletion before inviting users.

## Limits and operations

The production check intentionally reports two HSTS advisories (`security.W005` and `security.W021`): subdomain coverage and browser preload are disabled. HTTPS enforcement and secure cookies are enabled. Enable those HSTS options only after confirming every subdomain uses HTTPS and understanding the long-lived preload commitment.

Free Render sleeps when idle; the first visit can be slow. AI requests run with a 60-second timeout and may fail under quota/concurrency pressure; a clearly labelled standard checklist remains available. Do not enable paid fallback models or automatic upgrades. Periodically delete usage-counter records older than 30 days and run `manage.py clearsessions` from a trusted local terminal connected to the production database.

Self-service password-reset email and account deletion screens are not implemented. For the private pilot, create an administrator locally using production environment values and `manage.py createsuperuser`, provide testers a real support contact, and handle recovery/deletion through verified requests. These remain public-release tasks, along with broader load testing and provider/privacy review.

Official setup references: https://render.com/docs/deploy-django , https://render.com/docs/free , https://neon.com/docs/introduction/plans , https://openrouter.ai/google/gemma-4-31b-it:free
