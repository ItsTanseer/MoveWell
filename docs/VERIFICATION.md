# Verification

## Week 11 — reviewable replanning

The dashboard now prompts for a plan review after move, provider booking, ticket, appointment or task edits. A separate draft previews revised dates for untouched planned tasks, protects edited/progressed tasks, checks prerequisite order, identifies overlapping confirmed bookings, and compares saved confirmed costs with the move budget. Local Ollama can explain the proposal, with an instant built-in fallback. Approval saves only checked task dates; stale or expired reviews cannot be applied. Migrations `0014` and `0015` were applied to the existing PostgreSQL database. No existing move, task or booking was modified by the migration. The full PostgreSQL suite passed **98 tests**; system checks, migration drift and `pip check` passed. A separate fictional-data request to the installed local Ollama model returned a valid explanation with three next steps. See the [week 11 guide](PHASE-11-GUIDE.md).

## Weeks 9–10 — booking confirmation and calendar

Moving day now creates one all-day appointment from the date saved with the move. Migration `0013` backfilled the existing move and retired all-day ticket placeholders lacking both travel times. The already connected Google account was synced after migration: two events saved, zero failures. The journey form now asks for one travel date, departure and arrival times, and an arrival date only for a later-day arrival. A confirmed ticket without both times remains a ticket record but has no confirmed calendar event.

The direct booking flow now distinguishes **Selected** from **Confirmed**. Confirmed providers with a saved start time and confirmed train or flight tickets create owner-scoped appointments; changes update the same appointment. The dashboard separately shows task estimates and confirmed provider/ticket costs. Migrations `0010` and `0011` applied to the existing PostgreSQL database; `0011` backfills any qualifying earlier bookings without changing their booking records. No confirmed provider with a time or confirmed ticket was present in the local database at migration time.

Google Calendar OAuth and event sync are implemented with a stable per-appointment event ID, encrypted refresh tokens, update/delete behavior, retry after errors, and an explicit user disconnect. The user-facing setup and verification steps are in the [week 10 guide](PHASE-10-GUIDE.md). The live Google OAuth flow has **not** been tested because the project has no Calendar OAuth client credentials; automated tests mock Google responses. The full Django suite passed with **91 tests**, and migration drift, system checks, and `pip check` passed. The sections below record earlier phase-specific checks at the time they were run.

## Train and flight travel

The SerpApi seller lookup previously sent only a `booking_token` and received HTTP 400 (`Missing departure_id parameter`), while MoveWell showed a generic unavailable message. It now carries the original route/date and passenger options into the seller request. A live read-only Patna–Delhi check returned seller options, and the corrected MoveWell page rendered 18 booking handoffs. Travel regression tests cover the request parameters and airline-first display. A seller's price and availability can still change at checkout.

Each move has a private travel page with user-entered journey records. Confirmed tickets require a reference; dates and passenger count are validated, and journeys can be archived/restored. Migration `moves.0009_travelbooking` applied to PostgreSQL. The search page starts with trains only; the Travel type dropdown switches to a separate flight form and search. Train stations use RailCore suggestions and require a selected station code. Kiwi's public MCP endpoint was probed successfully with a real Patna–Mangalore flight search; Udupi required a nearby-airport fallback. With a SerpApi key, airline booking options appear before other sellers; without a key, Kiwi remains the default. Mocked tests cover both flight providers, sorting, owner access, airline-first handoffs and missing-link fallback. SerpApi handoff has not been tested live because its key is not configured; see the [travel guide](TRAVEL-BOOKING-OPTIONS.md). MoveWell does not issue tickets.

After the RailCore key was configured, live Patna–Delhi results returned priced trains. The earlier train-card links all opened the same IRCTC search page and implied the chosen train would carry over. Cards now link by validated five-digit train number to the corresponding ConfirmTkt seat-availability page, an IRCTC-authorised booking partner. The selected train opens there; the boarding station, destination, date and class must still be chosen on that site. No selected-train IRCTC deep link has been verified.

## Contact details in Google result cards

Search cards show Google-listed phone numbers and websites before shortlisting; missing details are labelled. Business email is unavailable from Places. Search uses one Text Search request with phone and website fields for up to ten results, and does not persist those contact fields. The 24 provider/dashboard tests passed. One live transport search with the configured key returned 10 results, 9 with a phone number and 6 with a website. The added fields use Google's Text Search Enterprise tier; see the [field table](https://developers.google.com/maps/documentation/places/web-service/data-fields) and [billing guide](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing/).

## Direct provider booking flow

Gmail OAuth and automatic reply checking were removed at the user's request. No Gmail connections or candidate records existed before the removal migration. The provider shortlist now links to a direct contact and booking progress page. Search supports movers, cleaners, goods transport, packing help, storage, and furniture assembly or handyman services; manual **Other** remains available. Manual providers can be saved with a phone number, website, or neither for a physical shop. Older quote request and reply records remain available, without links in the main flow. Migrations 0006–0008 applied to the existing PostgreSQL database. The full suite passed (58 tests) before the optional phone field was added; the 24 provider and dashboard tests passed after it. Django checks, migration drift check, and dependency check passed. See the [booking guide](BOOKING-GUIDE.md).

## Weeks 6–7 and provider adjustments

On 20 December 2026, migration `moves.0004_quoterequest_quotereply` applied to the existing PostgreSQL database. The original account, move, 14 tasks and saved provider remained present. The full Django suite passed: 53 tests, with no system-check or migration-drift issues. `pip check` reported no broken requirements. The new tests cover consistent quote draft content, manual sent status, cross-account access, pasted replies, PDF extraction and private downloads, invalid PDFs, and mismatched provider/request associations. Real Google requests and sending email were not performed; those require the user's configured key and mail app.

The provider search form defaults to the move's origin, and its search area remains editable. New Google shortlists show the fetched name as the initial label, which the user can rename. Existing shortlists keep their current saved labels. Uploaded originals are stored under ignored `private_media/`; back up this directory along with PostgreSQL.

Week 3 completed and verified on 20 December 2026 in `D:\Projects\Moving Coordinator Agent`.

## Results

| Check | Result |
| --- | --- |
| Environment | Relocated Python 3.13 virtual environment works; pip dependency check passes; versions in requirements.lock |
| PostgreSQL | PostgreSQL 17 container healthy; bound to 127.0.0.1:5432 |
| Migrations | Initial schema and additive week-3 migration applied to PostgreSQL |
| Migration drift | No changes detected |
| Django system checks | No issues |
| PostgreSQL test suite | 28 tests passed, 28.566 seconds |
| SQLite fallback test suite | 28 tests passed, 21.874 seconds |
| Real local model | qwen3.5:0.8b returned a valid 12-task plan with 3 tailored instructions using fictional data |
| Real Chrome acceptance test | 1 comprehensive test passed, 76.868 seconds, using an isolated PostgreSQL test database |
| Browser flow | Login, move creation, real local AI preview/save, HTMX status, custom task edit, archive/restore and safe plan refresh passed |
| Responsive UI | Checked at 1280 × 900 and 390 × 844; mobile horizontal-overflow assertion passed; screenshots inspected |
| JavaScript disabled | Standard task status form submission passed |
| Local assets | Browser flow passed while all external browser requests were blocked; no external requests or JavaScript errors observed |
| Live HTTP | Running app at 127.0.0.1:8000 returns HTTP 200 after login redirect |
| Existing records | One existing account and one existing move remain; no browser-test tasks or drafts were saved in the real database |

The normal suite covers the original account/move functionality plus service selection, local-timezone dates, short-notice moves, historical moves, preview-only generation, idempotent saving, dependency creation, preserving user edits and progress, stale/expired previews, plan-version conflicts, cross-account routes, CSRF and POST-only actions, prerequisite completion, HTMX partial responses, archive/restore, custom tasks, dependency loops and foreign references, HTML escaping, invalid statuses, structured-plan validation, AI fallback, request data minimization, local-date rollover, decimal normalization and the task-note length limit.

Test accounts and moves were removed with their test databases. The real-model diagnostic uses fictional details and saves no records. The browser acceptance test uses the real local model, but the normal 28-test suite mocks network responses and requires no model inference.

## Historical week 3 scope and limitations

Week 3 adds reviewed plan generation and task tracking. Rules select core checklist tasks and calculate dates/dependencies; local AI tailors the summary and task instructions. It is not unrestricted autonomous execution. Provider discovery, actual bookings, payments, email and calendar integration remain later phases. Appointments are still an admin-only foundation.

The earlier week-1/2 browser automation limitation was resolved by running a headless Chrome acceptance test with Playwright. The checked screenshots are in the ignored `work/browser-check/` directory. This does not certify every browser, device or future model response. Small local models can still produce unsuitable advice; the preview requires user review and invalid structured responses trigger a visibly labelled built-in fallback.

The local server is running from the D: project folder at http://127.0.0.1:8000/. PostgreSQL and Ollama were running at handoff. They may stop after a reboot or session restart. Follow [Phase 3](PHASE-3-GUIDE.md) for exact startup steps. This remains a local development build.
