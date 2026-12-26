# Week 6 — quote request drafts

The app prepares a consistent request using your saved move date, time zone, old and new addresses, home size, selected services, and access notes. It does not send mail automatically.

Update: drafts are now written for the shortlisted provider's service. Movers receive a loading/transport/unloading request; cleaners receive a move-out cleaning request at the old home; transport providers receive a vehicle request. Blank access notes are omitted entirely. Existing drafts are not silently replaced: open one and click **Rewrite with the current service template and move details**, review the new text, then **Save draft**. This protects edits you made to earlier drafts.

Google Places does not return business email addresses. On a Google provider's draft page, click **Find website or phone**. The app asks Google for current contact fields only then; this may use an Enterprise tier request and your key's quota. If neither is available, the page says no direct contact is available and offers the Google listing; you can visit the business in person. A manually added provider uses its saved contact link. The email field is optional and is only for an address you have verified yourself. The saved draft can be copied into a website form or used for a phone call.

1. Open your move, then **Providers**.
2. Shortlist a provider. Google search starts with your current address as the search area. Edit **Search near** if you need another area.
3. Click **Draft quote request** on that provider.
4. Read the generated message and correct any missing or sensitive details. Enter the provider's email if you have it.
5. Click **Save draft**. Reopen it, then click **Open in mail app**. Confirm the recipient and send it yourself.
6. Return to **Quote requests** and click **I sent this** only after you actually sent it. Use **Undo sent record** if you marked it by mistake.
7. Repeat for other providers. If you change move details, review existing drafts again before sending.

A `mailto:` link needs a configured mail app. You can copy the saved subject/body into webmail if needed. No provider is contacted by saving a draft. Sent status is recorded manually.

To restart: open Docker Desktop; in PowerShell run `Set-Location 'D:\Projects\Moving Coordinator Agent'`, `docker compose up -d --wait`, `& .\.venv\Scripts\python.exe manage.py migrate`, then `& .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000`.
