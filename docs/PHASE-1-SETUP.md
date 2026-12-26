# Phase 1 — exact Windows setup and startup

## What is already implemented

The Django project, PostgreSQL Compose configuration, registration/login/logout, account-isolated dashboard, local environment file, dependency lock file and database migration are supplied. The .env file is local and ignored by Git. Do not share it.

This is the original setup guide, updated for the D: project folder. For the current week-3 startup and local AI instructions, use [Phase 3](PHASE-3-GUIDE.md). The existing environment and database were verified after the move; installation steps below are for rebuilding or another machine.

## 1. Open the project

Open PowerShell (Windows Terminal is fine). Paste:

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
```

If you relocate the folder, change this path. All remaining commands assume this working directory.

## 2. Verify Python

```powershell
python --version
```

Python 3.13 was available on this machine. If using another machine, install Python 3.13 from python.org with the PATH option enabled, then reopen PowerShell.

The .venv was created during implementation. If it is missing or you moved the project to another computer, recreate it:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.lock
```

Using the executable directly avoids PowerShell activation-policy problems.

## 3. Local configuration

The implementation creates .env from .env.example with a generated secret. If .env is missing, run:

```powershell
Copy-Item .env.example .env
& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64))"
notepad .env
```

Copy the printed secret into SECRET_KEY. Save and close Notepad. Keep DEBUG=true for local development. Leave the PostgreSQL variables at their example values for the local demo. The database password is a local development password, not a production credential.

## 4. Start PostgreSQL

Open Docker Desktop from the Start menu. Wait until its engine reports running. If Docker requests WSL installation, reboot or license acceptance, complete those steps in Docker Desktop first. Then:

```powershell
docker compose up -d --wait
docker compose ps
```

The db service should show healthy. First startup downloads the PostgreSQL image, so internet access is needed. Database data persists in the moving_data Docker volume.

If port 5432 is already occupied, edit POSTGRES_PORT in .env to 5433 and run docker compose up -d --wait again. Both Compose and Django read this setting.

## 5. Apply migrations and run checks

```powershell
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py check
& .\.venv\Scripts\python.exe manage.py test
```

Expect no system-check issues and a passing test suite. Tests use a separate test database. The Compose development role can create it. Do not point the test command at a production database.

## 6. Start the website

```powershell
& .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Keep this terminal open. Visit http://127.0.0.1:8000/ in your browser. It should redirect to login. If port 8000 is busy, use 8001 and visit that port instead.

Click Create an account. Choose your own username and a strong password; no preconfigured account is provided. After registration you are signed in automatically.

Enter a username and the same password in both password fields, then submit the form. Follow any password-validation messages shown. You should land on an empty dashboard. Keep your password yourself; email-based password reset is not implemented in this phase.

## 7. Optional administrator

Open a second PowerShell window, navigate to the project, and run:

```powershell
& .\.venv\Scripts\python.exe manage.py createsuperuser
```

Follow the prompts. Visit http://127.0.0.1:8000/admin/. A superuser is trusted staff and can inspect all accounts and moves. Ordinary registered users cannot access admin.

## 8. Stop and restart

Ctrl+C stops Django. To stop PostgreSQL without deleting its data:

```powershell
docker compose stop
```

Next time, run docker compose up -d --wait and the runserver command. Do not use docker compose down -v unless you intentionally want to erase the project's database volume.

## Temporary fallback if Docker cannot run

This is a separate local SQLite database, not your PostgreSQL data:

```powershell
$env:USE_SQLITE='1'
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py runserver
```

Return to PostgreSQL in a new terminal, or run Remove-Item Env:USE_SQLITE before running Django. Accounts created in one database do not appear in the other.

## Troubleshooting

- Docker pipe/daemon error: start Docker Desktop and wait for the engine.
- PostgreSQL connection refused: run docker compose ps and docker compose logs db.
- Password authentication failed: check .env. Changing POSTGRES_PASSWORD does not change credentials in an already initialized volume; use the existing password or deliberately migrate/reset a disposable development database.
- Missing table: run manage.py migrate with the same database environment as runserver.
- DisallowedHost: use localhost/127.0.0.1, or explicitly add your development hostname to ALLOWED_HOSTS.
- CSRF error: refresh the page and sign in again; use one hostname consistently.
- Missing styling: refresh the browser and confirm the server serves /static/app.css. Bootstrap and HTMX are now bundled locally.

No Gemini, Google Maps, Gmail or Calendar keys are needed for this phase.
