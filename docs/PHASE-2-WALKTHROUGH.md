# Phase 2 — create, edit and verify a move

## What is already implemented

Move creation, detail and editing screens; private dashboard; PostgreSQL models and migration for Move, Task and Appointment; validation for dates, budget, supported currencies/home sizes, addresses and IANA time zones.

## 1. Create your first move

Start the server using Phase 1. Register or sign in. Click Plan a move (or Create your first move).

Enter:

1. Title: e.g. My apartment move.
2. Move date: choose today or a future date from the date picker.
3. Timezone: e.g. Asia/Kolkata, Europe/London, America/New_York or UTC. This must be an IANA name, not IST or GMT+5:30. It records the move's zone for later scheduling; week 2 uses dates only.
4. Current address and new address: use distinct locations. For a demo, use clearly fictional addresses.
5. Home size: select a supported size.
6. Budget: a nonnegative number with at most two decimal places.
7. Currency: choose the currency for this move. The app does not convert currencies.
8. Movers, cleaning and transport: check the help you need. Leaving all unchecked means self-managed.
9. Access notes: describe stairs, lift availability, parking, or large furniture.

Click Save move. You should see a success message and the saved details. No provider has been contacted or booked by saving this form.

## 2. Edit it

Click Edit move. Change the budget, notes or date and save. Reopen the dashboard and confirm the updated values appear. After a saved move becomes historical, its existing past date can remain while editing other fields; choosing a different past date is rejected.

## 3. Check validation

Try a negative budget, an invalid time zone, or the same origin and destination. The form should remain open with a field error and retain your other entries. Correct the field and save.

## 4. Check private accounts

Copy your move detail URL. Sign out using the navigation button. Open a private/incognito browser window, register a second account, and paste that URL. Expect 404. The second account's dashboard should contain none of the first account's moves. This also applies to editing URLs. Anonymous users are redirected to sign in.

## 5. Task and appointment foundation

Week 3 now implements task generation and customer task editing: see [Phase 3](PHASE-3-GUIDE.md). The following admin instructions remain optional. If you created a superuser, open /admin/ to add records for development:

- Task: select a move, title, due date, status and optional notes.
- Appointment: select a move, title, start/end time, confirmation state and optional booking reference. End must be after start. Admin times use UTC; customer-facing time-zone conversion belongs to the scheduling phase.

Tasks now also appear in the customer checklist. Appointments remain an admin-only foundation; there is no live calendar connection yet. external_event_id is reserved for later Google Calendar synchronization.

To try this optional admin workflow exactly:

1. Complete Phase 1, step 7 to create a superuser. Open http://127.0.0.1:8000/admin/ and sign in with that superuser's credentials.
2. Under Moves, click Add beside Tasks. Select your move, enter a title such as Pack kitchen, select a due date, leave status as Planned, and click Save.
3. Return to the admin home. Click Add beside Appointments. Select the same move and enter a title such as Demo pickup.
4. Enter a future start date and time and an end date/time one hour later. Both are UTC. Leave Confirmed unchecked and booking reference and external event ID blank. Click Save.
5. Reopen each record from its admin list to confirm it persisted. This does not create a provider booking or calendar event. Tasks appear in the move checklist. Appointment records do not yet appear in a customer calendar.

## 6. Run the regression checks

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
& .\.venv\Scripts\python.exe manage.py test
& .\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

The suite checks registration/login/logout, anonymous redirects, ownership isolation, forged owner fields, create/edit persistence, invalid values, CSRF and appointment duration. No new migration should be needed after checkout.

## Your remaining manual work

Create your own login and enter the details of a demo or real move. Optionally create an administrator. No training dataset, payment details, provider account, AI key or Google authorization is required. Do not publish the development configuration on the internet; public deployment is a later phase.
