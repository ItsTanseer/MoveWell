# Agreed roadmap and current scope

This roadmap was supplied by the user during the weeks 4–5 implementation. It is saved here as the original scope. The current product direction is direct provider contact and booking without Gmail or required quote documents; see the [booking guide](BOOKING-GUIDE.md).

| Week | Scope | Working result |
| --- | --- | --- |
| 1 | Django, PostgreSQL Docker, environment, login, basic dashboard | Private accounts and moves |
| 2 | Move details and Move/Task/Appointment models | Create and edit moves |
| 3 | Rules working backward from moving day and task dependencies | Editable moving plan |
| 4 | Timeline, budget summary, next-action panel, task states, HTMX | Understand progress and what needs attention |
| 5 | Google Places movers/cleaners, manual providers, source/contact information, shortlist | Find and shortlist providers without building a directory |
| 6 | Standard quote-request drafts and user-recorded sent state | Comparable requests to several providers |
| 7 | Private PDF/image/email uploads and PyMuPDF extraction | Attach provider replies |
| 8 | AI extraction into validated, user-correctable quote data | Compare quotes and flag unclear fields |
| 9 | Offer selection, booking/contact handoff and recorded confirmation | Confirm only after the user records details |
| 10 | Google Calendar OAuth, confirmed appointment events and stored event IDs | Calendar synchronization |
| 11 | Reviewable replanning with timing, dependency and cost checks | Handle changed dates/availability |
| 12 | Pilot, fixes, demo deployment and walkthrough | Tested end-to-end release |

Current implementation covers weeks 1–7 and 9–11. Week 8's quote extraction is deferred because the user chose a direct contact and booking flow without required quote documents. Week 9 tracks selected and confirmed providers and tickets, week 10 syncs confirmed appointments with Google Calendar, and week 11 provides a reviewable change proposal with local AI explanation, Python timing/dependency/cost checks, and explicit approval. See the [week 11 guide](PHASE-11-GUIDE.md). Week 12 remains future work. The user chose free local AI; Ollama replaces the earlier Gemini assumption. No paid AI dependency has been introduced. Google provider search separately requires a project-owner key. Public Google Calendar access still needs production OAuth setup and any verification required by Google.

Budget values show user-entered task estimates and confirmed provider/ticket costs separately. Google listings retain IDs and user-owned labels/notes, with business details loaded live to respect Places storage restrictions; manual provider names and contact pages are saved directly.
