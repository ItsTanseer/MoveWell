# Phase 5 — provider search and shortlist

Project: `D:\Projects\Moving Coordinator Agent`.

## What is implemented

- Search movers, cleaners, goods transport, packing help, storage, or furniture assembly by area using Google Places API (New).
- Show current business name, address, phone number and website when Google lists them, Google Maps link, and required attributions. Google Places does not provide business email addresses.
- Shortlist Google options without entering a directory by hand.
- Add providers manually, including transport or another service.
- Edit your provider notes/labels, archive and restore options.
- Keep each move's shortlist private to its owner.

Manual entry works immediately. **Google search requires you to obtain a key and add it to `.env`.** No key was configured during implementation, so the automated Google tests use fictional fixtures. Live results still need the manual setup and smoke check below.

Phone and website fields use the **Text Search Enterprise** tier. A search remains one request for up to 10 cards; the app does not make a separate details request for every result. Check the current [Places field tiers](https://developers.google.com/maps/documentation/places/web-service/data-fields) and [billing rules](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing/) when choosing quotas. Contact details are displayed for the search only and are not saved in the shortlist.

## 1. Try the feature without any key

1. Open http://127.0.0.1:8000/ and sign in.
2. Open your move and find the **shortlisted providers** link in its dashboard.
3. Click it, then **Add provider manually**.
4. Enter the business name and choose Mover, Cleaner, Transport or Other.
5. Enter its website or contact-page URL, for example a legitimate business page you already know.
6. Optionally enter where you found the provider and your notes.
7. Click **Save provider**.

The provider appears in your shortlist. **Open contact page** opens the saved external page in another tab. No message or booking is sent. Use **Edit provider** to correct details. Use **Archive provider** and the **Archived providers** section to remove/restore an option without deleting it.

Duplicate manual entries with the same name, contact URL and service on the same move are rejected. Contact links must be valid HTTP/HTTPS URLs and cannot contain embedded login credentials.

## 2. Recommended prototype setup: Maps Demo Key

Google documents a no-cost Maps Demo Key for eligible personal Google accounts, with Places API (New) support and daily limits. It is for prototyping, not production, and does not require entering billing information. Check current eligibility and limits in [Google's Demo Key guide](https://developers.google.com/maps/billing-and-pricing/demo-key-setup).

1. Open that official guide in your own browser.
2. Sign in with an eligible personal Google account.
3. Click **Get a Demo Key** and complete Google's displayed terms/setup steps.
4. Copy the resulting key privately. Do not paste it into chat or source code.
5. Open PowerShell:

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
notepad .env
```

6. Add or replace this line:

```dotenv
GOOGLE_PLACES_API_KEY=YOUR_KEY_HERE
```

7. Replace `YOUR_KEY_HERE` with your actual key. Save and close Notepad.
8. Stop Django with Ctrl+C in the terminal running it, then restart:

```powershell
& .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

If the agent started the server and there is no terminal you can stop, ask it to restart the local app after you finish editing `.env`. Do not share the key in that request.

The key stays on the Django server. It is sent to Google in an API header, not embedded in the browser or a link. `.env` is ignored by Git; `.env.example` contains only an empty setting.

## 3. Alternative: a standard Google Cloud key

If a Demo Key is unavailable or you later deploy a production app, use a Google Cloud project with **Places API (New)** enabled and an appropriate server-side API key. Standard Places usage requires account/billing configuration and can incur charges. Review [Google's current usage and billing documentation](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing) before choosing this route.

1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Select or create the project you intend to use.
3. Complete billing setup only if you decide to use standard billed access.
4. Open **APIs & Services → Library**, find **Places API (New)**, and enable it.
5. Open **APIs & Services → Credentials**, create or select an API key, and restrict its API access to Places API (New).
6. Apply an application restriction appropriate to a server-side request. Browser-referrer restrictions are not suitable for this Python backend; for a stable deployment, configure the server's outbound IP restriction. Follow the current Console guidance for your environment.
7. Configure quotas and monitoring appropriate to your intended usage. A budget notification alone is not a hard spending cap.
8. Put the key in `.env` and restart Django as above.

The code requests a limited set of fields rather than `*`: ID, display name, address, Maps link, business status and attributions. Name/address fields can trigger Google's Pro-level search/detail billing. It does not request ratings, reviews, photos, telephone numbers or business websites. A Maps listing is the contact link. See [Text Search documentation](https://developers.google.com/maps/documentation/places/web-service/text-search).

## 4. Search and shortlist

1. Open a move's **Provider shortlist**.
2. Click **Find providers**.
3. Choose **Movers** or **Cleaners**.
4. Enter a city or area, including the country if needed, for example `Pune, India`.
5. Click **Search Google Places**.
6. Review up to ten returned options. Open a listing to check its details if useful.
7. Click **Shortlist provider** on an option.
8. Repeat the search to add other options. Already-saved options are labelled **Already shortlisted**.

Only the selected service and typed search area are sent. The search does not automatically send your full move addresses, budget, task list or access notes. Businesses marked closed by Google are excluded from search results. Other results still require you to verify availability and suitability directly.

If no results match, try a broader nearby area or add someone manually. The app never replaces missing real results with sample businesses.

## 5. Why Google shortlist entries have labels and live details

Google restricts saving listing content such as business names and addresses; place IDs are exempt. The app therefore persists the Google place ID, selected service, source and your own label/notes. It displays fetched business details live and does not store them in the application database. See [Google's Places policies](https://developers.google.com/maps/documentation/places/web-service/policies).

After adding a Google option:

1. It appears with an initial label such as **Mover option 1**.
2. Click **Load live details** to see its current business name and address from Google. This makes one details request and consumes API quota.
3. Click **Edit provider** to add your own memorable label, for example `First mover option`, and notes such as `Ask about musical instruments`.
4. **Open Google Maps** remains available using the saved place ID, even if the API key is temporarily unavailable.

Opening the shortlist itself makes no Google request. Live details load only when you press the button. Google response pages are marked not to be cached. Names/contact links entered independently through the manual-entry form are stored directly.

## 6. Manual live smoke check after adding your key

1. Search a city where you expect moving companies to exist.
2. Confirm you receive actual business names and see the Google Maps attribution.
3. Open one listing and verify it is the business described.
4. Shortlist it, then click **Load live details**. Confirm the name matches.
5. Add your own label and note; refresh the page and confirm those persist.
6. Run the same search again. Confirm that saved option cannot be added twice.
7. Archive and restore it.
8. Sign in to a different account or use your private-account check from Phase 2; the other account must not see this move or shortlist.

These external steps cannot be fully verified without your key. No billed Google calls were made during implementation.

## 7. Troubleshooting

| Message or issue | What to do |
| --- | --- |
| Google search is not configured | Add `GOOGLE_PLACES_API_KEY` to the D: project's `.env`, then restart Django |
| Google rejected the request | Check the key, Places API (New) access, key restrictions and whether your Demo/standard project setup is valid |
| Quota reached | Wait for the applicable quota reset or use manual entry; do not enable paid access unintentionally |
| Search temporarily unavailable | Check internet access and retry later; the manual shortlist still works |
| No matching providers | Try a larger nearby city or include country information |
| Search result expired | Search again; shortlist tokens expire after ten minutes |
| Provider already saved | Open the shortlist or its archived section; duplicates are prevented for the same Google place/service |
| Saved Google name is not visible | Click Load live details; the persistent text is your own label |
| Listing no longer available | Open the saved Maps link to check, or archive the option and search again |
| Key changes have no effect | Restart the Django process; `.env` values are loaded at startup |
| A provider cannot handle my move | Archive it and look for another option; search does not guarantee capability, price or availability |

## 8. What this phase does not do

Shortlisting does not send a quote request, negotiate, hire anyone, reserve transport, charge money or mark a task confirmed. Those steps belong to later roadmap phases. Your free local AI remains Ollama and does not depend on this Google key.

Privacy and terms pages are included at `/privacy/` and `/terms/`, with links in the footer. Before public release, the operator must review them and supply appropriate deployment/operator details. This is still a local development build.

## 9. Repeat automated checks

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
& .\.venv\Scripts\python.exe manage.py test
& .\.venv\Scripts\python.exe manage.py check
& .\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

The normal suite mocks Google HTTP responses, uses a temporary test database and makes no real Google calls. The optional Chrome tests also exercise provider search with explicitly fictional fixtures. Follow [verification](VERIFICATION.md) for the recorded results. The existing account and saved move are never used as browser-test fixtures.
