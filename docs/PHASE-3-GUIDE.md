# Phase 3 — free local AI planning and task tracking

Project folder: `D:\Projects\Moving Coordinator Agent`.

## 1. What is implemented

You can generate a moving checklist, review a preview, save the plan, update task status, add and edit your own tasks, and archive or restore tasks. The checklist shows suggested due dates, prerequisites, overdue items and completion progress.

Two planning modes are available:

| Mode | What it does | What you need |
| --- | --- | --- |
| Free local AI (Ollama) | Builds a service-aware checklist, then uses your local Qwen model to tailor instructions and the plan summary to your home size, budget and access notes | Ollama running with the configured model installed |
| Built-in checklist | Builds the same dated checklist immediately using the move date and selected services | Only the app and database |

AI inference runs on your own computer. There is no paid AI API, API key, billing account, training dataset or subscription in this implementation. Existing local hardware performs the work. The configured model is `qwen3.5:0.8b`, which was already installed on your computer. The model creates advice, while application rules choose the core tasks, calculate dates and maintain prerequisites. This hybrid design keeps task tracking usable if the small local model returns invalid output.

**Important scope:** this phase plans and tracks work. It does not contact providers, book transport, hire people, send email, make payments or create calendar events. Marking a task Confirmed records something you have confirmed yourself.

## 2. What you need to do now

1. Open [the local app](http://127.0.0.1:8000/). If it is already open, refresh the page.
2. Sign in with your existing account. Your original PostgreSQL database is retained.
3. Open an existing move. If you are on its edit screen, click **Save move** to return to its detail screen.
4. Scroll to **Moving checklist** and click **Generate plan**.
5. Leave **Free local AI (Ollama)** selected and click **Generate preview**.
6. Wait for the preview. The model may need extra time for its first request after startup. A request times out after 120 seconds; subsequent requests are usually quicker, depending on your computer's load.
7. Look for **Local AI assisted** at the top. Some task notes will contain **Local AI suggestion**. Read the suggestions and dates.
8. Click **Save this plan**. The preview becomes your saved task checklist.

If the top says **Built-in checklist** and displays an AI error notice, the AI request did not succeed. You may save that built-in plan or follow the troubleshooting section and generate again. The app never labels fallback content as an AI result.

**No setup or model download is required on this computer if Ollama and Docker are already running.** You do not need to enter sample rows or construct a dataset.

## 3. Restart after closing the app or rebooting

### Start the services

1. Open **Docker Desktop** from the Windows Start menu and wait for its engine to run.
2. Open **Ollama** from the Start menu. It normally runs in the background. Keep it running when using local AI.
3. Open PowerShell and run:

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
docker compose up -d --wait
docker compose ps
ollama list
```

The database should show **healthy**. The model list should include `qwen3.5:0.8b`. Compose has an explicit project name, `moving-coordinator`, so moving the source folder does not create a different database volume.

### Start Django

In the same PowerShell window:

```powershell
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Keep this window open. Visit http://127.0.0.1:8000/ in a browser. Your account and saved moves remain in PostgreSQL between restarts.

If the server is already running, do not start a second copy on the same port. Use the existing one. If you deliberately use port 8001 instead, change both the command and browser address to 8001.

## 4. Work through the checklist

### Update status

1. Find a task.
2. Choose a status in its **Status** dropdown.
3. Click **Update**. With JavaScript enabled, the checklist refreshes without reloading the entire page. Standard form submission also works with JavaScript disabled.

| Status | Suggested meaning |
| --- | --- |
| Planned | You have not started it |
| Waiting | You are waiting for a response or another step |
| Quoted | You received a quote |
| Selected | You chose an option |
| Confirmed | You independently confirmed the arrangement |
| Completed | The work is finished |

Not every task needs every status. You may move a packing task directly from Planned to Completed.

If the app asks you to complete prerequisites first, read the **Before completing** line. For example, packing supplies depend on completing the inventory. Complete the prerequisite, or archive it if it genuinely does not apply. Then update the task again. Reopening a prerequisite does not automatically undo completed work; the dependent task displays a review notice.

### Edit an existing task

1. Click **Edit task** beneath the task.
2. Change its title, date, status, notes or prerequisites.
3. Leave the date empty if you do not want a due date.
4. Click **Save task**.

Notes allow up to 3,000 characters. A task cannot depend on itself or create a dependency loop. Prerequisites must belong to the same move.

### Add a custom task

1. Click **Add task** beside the checklist heading.
2. Enter a title, for example `Collect spare keys`.
3. Optionally enter a date, notes and prerequisite tasks.
4. Choose a status and click **Save task**.

Custom tasks contribute to progress just like generated ones. They remain when you refresh the plan.

### Archive and restore

1. Click **Archive** on a task you no longer need.
2. It moves into **Archived tasks** below the checklist.
3. Archived tasks are excluded from completion progress and stop blocking other tasks.
4. To restore one, expand **Archived tasks** and click **Restore**.

Archiving preserves the record; it does not delete it. After restoring a prerequisite, review any dependent tasks you already completed.

## 5. Change move details and refresh the plan

1. Click **Edit move**, change the date, services, budget or other details, and save.
2. A notice will say the saved plan is based on older details.
3. Click **Refresh plan** and generate a new preview.
4. Review it and click **Save this plan**.

The refresh rules are deliberately explicit:

- Untouched generated tasks still marked Planned receive updated instructions and suggested dates.
- Missing generated tasks are added once.
- Tasks you edited, changed status on, or archived are preserved, including their dates. They show **Your version**.
- Custom tasks are preserved.
- Tasks for services you removed are retained. Archive those you no longer need.
- Saving the same preview again does not create duplicate tasks.

Because your changes are protected, you must manually adjust the dates of edited or progressed tasks if the move date changes. A preview labels protected tasks so you know its proposed values will not replace your saved version.

Previews expire after 24 hours and also become stale if the move, saved plan version or local calendar date changes. If asked for a fresh preview, generate one again. Nothing is overwritten by an out-of-date preview.

## 6. How dates and selected services work

The planner uses the move's IANA timezone when deciding what today means. Preparation tasks are scheduled relative to moving day. If a suggested preparation date has already passed, it moves to today. This is a suggested checklist, not a guarantee that every service can be arranged at short notice.

Movers, cleaning and transport tasks are included according to the checkboxes on the move form. If movers are not selected, a task suggests arranging friends/family help. A task asks you to check whether a mover quote already includes transport, so you can archive unnecessary duplicate arrangements.

New plans cannot be generated for a move date in the past. You can still view and update its existing tasks. Update the move date first if you intend to plan a future move.

## 7. Verify local AI independently

Open a second PowerShell window:

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
& .\.venv\Scripts\python.exe -u manage.py check_local_ai
```

Expected result: `Local AI passed: valid structured plan ...`. This diagnostic uses fictional move details and does not create or edit database records. If it fails, use the troubleshooting table below.

## 8. Optional: another computer or a missing model

These steps are only needed if Ollama or the configured model is absent.

1. Install Ollama for Windows from [Ollama's download page](https://ollama.com/download/windows).
2. Open Ollama and reopen PowerShell so its command is on PATH.
3. Run:

```powershell
ollama pull qwen3.5:0.8b
ollama list
```

The pull downloads model files and requires internet access and disk space. Once installed, model inference uses the local runtime. No paid API key is involved. On this machine the model already exists, so do not repeat the download unnecessarily.

To choose a different **installed local model**, edit `.env` with Notepad:

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
notepad .env
```

Keep these entries, replacing the model name only if you intentionally switch models:

```dotenv
OLLAMA_MODEL=qwen3.5:0.8b
OLLAMA_TIMEOUT=120
```

Save the file, stop Django with Ctrl+C, restart it, and rerun `check_local_ai`. Do not select a cloud model if you want to keep inference local. Larger models may use more memory and take longer; changing the name alone does not install a model.

If Python's virtual environment is missing or does not work after another relocation, rebuild it using your installed Python 3.13, then install the exact dependencies:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.lock
& .\.venv\Scripts\python.exe manage.py migrate
```

Use the executable path shown throughout this guide; no PowerShell activation script is required.

## 9. Troubleshooting

| Symptom | Exact action |
| --- | --- |
| Browser cannot open the app | Run the Django startup command in section 3 and keep its terminal open |
| Docker pipe/daemon error | Open Docker Desktop, wait for the engine, then run `docker compose up -d --wait` |
| Account or move appears missing | Confirm you are using PostgreSQL, not a separate SQLite database. In PowerShell run `Remove-Item Env:USE_SQLITE -ErrorAction SilentlyContinue`, then restart Django. Do not delete Docker volumes |
| Local AI falls back to built-in | Open Ollama, run `ollama list`, check the model name in `.env`, then run `manage.py check_local_ai` |
| `ollama` command not recognized | Reopen PowerShell after installing Ollama; alternatively run `& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" list` |
| Ollama installed but not running | Open it from Start. Alternatively run `ollama serve` in a separate terminal and keep it open; do not do this if the service is already running |
| AI request is slow or times out | Allow the model to load, close memory-heavy apps, then try the diagnostic again. The built-in option remains available |
| AI diagnostic fails while runtime/model are available | Small models can return invalid task references or JSON. Generate again or use the built-in checklist. No invalid AI output is saved as a task |
| Plan preview rejected | Generate a new one; the move, plan version, date or preview lifetime changed |
| Completed is rejected | Finish or archive the listed prerequisite tasks first |
| Task did not change after refresh | It is protected because you edited it, changed status or archived it. Edit it manually if needed |
| A removed service still has tasks | Archive the service tasks you no longer need |
| Missing new database columns | Stop the server, run `manage.py migrate`, then start it again |
| Changes do not appear | Confirm PowerShell is in `D:\Projects\Moving Coordinator Agent`, restart Django, and refresh the browser |

## 10. Checks you can repeat

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
& .\.venv\Scripts\python.exe manage.py check
& .\.venv\Scripts\python.exe manage.py test
& .\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

The normal suite uses a separate temporary test database and mocked AI responses; it does not call the real model. `check_local_ai` separately tests the real model. See [verification results](VERIFICATION.md) for the executed checks.

For a manual acceptance check: generate and save a plan, complete Inventory, add a custom task, edit its notes, archive and restore it, then refresh the plan. Confirm the completed status and edited notes remain. Open the app at a narrow/mobile width and check that all controls are usable.

An optional automated Chrome test is supplied in `moves/browser_checks.py` and `scripts/browser-check.cjs`. It runs on an isolated test database and uses the real local model. It requires Node.js, Chrome and Playwright. This is a developer check, not a requirement for using the app. If you have those installed, set `NODE_BINARY` to your Node executable and `PLAYWRIGHT_MODULE_PATH` to the installed Playwright package directory, then run:

```powershell
& .\.venv\Scripts\python.exe manage.py test moves.browser_checks --noinput
```

## 11. Data and implementation notes

The local AI request includes date, timezone, home size, budget, currency, selected services and access notes. It excludes the account identifier and the two street-address fields. Any addresses you type into access notes are still part of those notes. The app calls Ollama at `127.0.0.1:11434`; there is no external provider integration in this phase.

AI text is treated as advice, validated with Pydantic and rendered as escaped text. The response schema restricts task references to valid checklist keys. The model cannot change ownership, mark tasks complete or perform bookings. Review advice before relying on it.

Stylesheets and HTMX are now served from the project's local `static` directory. Once dependencies and the model are installed, the planning UI does not need a CDN or internet connection.

Reference: [Ollama structured output documentation](https://docs.ollama.com/capabilities/structured-outputs) describes JSON-schema responses; [Ollama's Windows guide](https://docs.ollama.com/windows) covers its local runtime.
