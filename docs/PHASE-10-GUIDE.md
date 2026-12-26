# Week 10 — appointments and Google Calendar

MoveWell keeps an appointment list for each move. The moving date you save with the move automatically creates an all-day **Moving day** event. Confirmed provider bookings with a saved time and confirmed train or flight tickets with both departure and arrival times create timed appointments. You can also add your own appointment, such as a key handover, and mark it confirmed after arranging it. Connecting Google Calendar sends these events to your **primary** Google Calendar. Editing a move date or booking updates the same event; canceling or archiving a booking removes its event while the account remains connected.

The app uses each user's own Google consent. The project owner configures one OAuth client; ordinary users do not create Google Cloud projects or enter API keys.

## One-time setup for the person running the app

1. Install the new Python dependency and migrate the database. From PowerShell in `D:\Projects\Moving Coordinator Agent`:

   ```powershell
   & .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   & .\.venv\Scripts\python.exe manage.py migrate
   ```

   Migrations `0011`–`0013` prepare existing bookings and add a moving-day event for every saved move. Tickets without both times stop appearing as confirmed calendar events. The migrations do not contact Google. Existing move, provider, ticket, and task records stay in place.

2. In [Google Cloud Console](https://console.cloud.google.com/), create or choose a project. Open **APIs & Services → Library**, find **Google Calendar API**, and enable it. Then open **Google Auth Platform → Branding** and configure the consent screen. Under **Data Access**, add the `https://www.googleapis.com/auth/calendar.events` scope if the console asks for your app's scopes. For a personal or student prototype, choose **External** and leave the app in **Testing**. Add the Google accounts you will use under **Audience → Test users**. The test-user step is necessary for an External app in Testing.
3. Open **Google Auth Platform → Clients**. Create an OAuth client of type **Web application**. Add this exact **Authorized redirect URI** for the local server:

   ```text
   http://127.0.0.1:8000/calendar/google/callback/
   ```

   If you run Django on a different host or port, add that full callback URI in Google and set the same value in `.env`. `localhost` and `127.0.0.1` are different redirect URIs. The app's callback path and trailing slash must match exactly.
4. Open the project's `.env` file in an editor. Add your own OAuth client values. Generate a stable token encryption secret with `& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"` and paste its output after `CALENDAR_TOKEN_KEY=`. Do not post these values in chat or commit `.env`.

   ```text
   GOOGLE_CALENDAR_CLIENT_ID=your-client-id
   GOOGLE_CALENDAR_CLIENT_SECRET=your-client-secret
   GOOGLE_CALENDAR_REDIRECT_URI=http://127.0.0.1:8000/calendar/google/callback/
   CALENDAR_TOKEN_KEY=your-long-random-value
   ```

   Keep `CALENDAR_TOKEN_KEY` stable and backed up securely. Changing it makes stored connections unreadable until users reconnect. Use a separate, nondefault Django `SECRET_KEY` for a public deployment.
5. Restart Django so `.env` is reloaded. Sign in, open a move, choose **Appointments and calendar**, and click **Connect Google Calendar**. Select a test-user account and grant Calendar event access. MoveWell then sends moving-day events and confirmed timed appointments across your moves. Each user connects their own account once.

## Verify it in the app

1. Save a move. Its moving date appears automatically as an all-day event. Confirm a provider with a start time, or record a confirmed ticket with departure and arrival times. Open **Appointments and calendar** and check for **Synced to Google Calendar**. Check the primary calendar in the Google account you chose.
2. Change the moving date, provider time or ticket times. The existing Google event should update instead of another event appearing.
3. Change the provider back to Selected or archive the ticket. Its Google event should disappear. The local record remains so you can edit or restore it.
4. To add a separate meeting, click **Add appointment**, enter its title, start and end in the move's time zone, mark **Confirmed by the other party**, and save. Uncheck that box if canceled. Only confirmed appointments are sent to Google.
5. If an event shows a sync error, leave the local booking as saved and click **Sync now** on the calendar page after the connection is working again. Run **Sync now** once after updating an older installation to add existing moves' moving-day events and remove old all-day ticket placeholders. You may reconnect if access was revoked or expired. **Disconnect** removes the stored connection; it deliberately leaves existing events on Google Calendar for you to review or remove there.

The connection needs internet access from the Django server. Google may show a testing-app warning. Google states that refresh tokens for External apps in **Testing** expire after seven days for scopes such as Calendar events; reconnect when that happens. Publishing the OAuth app for general users is a separate launch task and may require Google verification. A live Google login cannot be verified by automated tests without your project's OAuth client and account; the tests use mocked Google responses to check event creation, updates, deletion, retries, ownership, and token storage.

Official setup references: [OAuth web server flow](https://developers.google.com/identity/protocols/oauth2/web-server), [Google Calendar event creation and IDs](https://developers.google.com/workspace/calendar/api/guides/create-events), and [Testing-mode refresh token lifetime](https://developers.google.com/identity/protocols/oauth2).
