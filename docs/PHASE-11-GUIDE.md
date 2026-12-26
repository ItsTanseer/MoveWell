# Week 11 — review a changed moving plan

Use this when your moving date, provider time, ticket time, appointment, or confirmed cost changes. MoveWell makes a **preview** first. It calculates new dates for untouched planned tasks, checks task prerequisites, compares confirmed booking times, and checks saved costs against your budget. You decide whether to apply the task-date changes. It never changes a provider's real booking or a ticket.

## What you need to do

1. Start the app as usual. If this is a fresh checkout, run `& .\.venv\Scripts\python.exe manage.py migrate` from `D:\Projects\Moving Coordinator Agent`; migrations `0014` and `0015` add the review records and dashboard signal. They have already been applied in this project folder.
2. Open a move that has a saved checklist. If it has no checklist yet, click **Generate plan**, review it and save it first.
3. Edit the changed information in its normal place:
   - **Edit move** for the moving date or budget.
   - **Services → Contact and book** for an agreed provider time or price.
   - **Your ticket records** for confirmed train or flight times or paid amount.
   - **Appointments and calendar** for a separate arranged appointment.
4. Return to the move dashboard. A **Review the updated plan** notice appears after these edits. Click it, or click **Review changes** beside the checklist.
5. Choose **Free local AI explanation** if Ollama is running, or **Built-in explanation** for an instant review. The local model writes only the plain-language summary and next steps. Python calculates dates, conflicts and budget figures. If Ollama is unavailable, the built-in explanation appears automatically; you can still continue.
6. Read the preview. **Task dates to update** lists the exact old and proposed dates. **Your dates kept** lists tasks you edited or progressed. **Timing checks** flags task-order conflicts and overlapping confirmed bookings. **Cost check** shows the move budget and saved confirmed costs. Task estimates are shown separately on the dashboard and are not added to confirmed costs again.
7. If a task-order conflict blocks approval, open the task from the checklist and correct its due date or dependency, then create a **fresh review**. A preview also becomes stale if a move, booking or task changes after it was created, or after 24 hours. In both cases, create a fresh review.
8. If the proposal works, click **Approve revised task dates**. If no task dates need changing, click **Acknowledge review**. The app saves only the proposed task dates and marks the review applied. Repeating approval does not apply it twice.

## Example: mover changes to noon

Open the mover under **Services**, enter the new agreed time, and save it only after the mover confirms it. If a cleaner is also booked while the mover is still working, the review warns about the overlap. Contact the cleaner yourself to agree a workable time, save the updated cleaning booking, then create a fresh review. MoveWell will not tell the cleaner that their appointment changed.

If moving day shifts, untouched planned checklist dates move with it. Tasks you edited, completed or archived keep their dates and progress. A changed service selection may require **Refresh plan** as well to add tasks for a newly selected service; the review only reschedules tasks already in the checklist.

## Checks and limits

- Task order is checked using **due dates** and saved prerequisites. The app blocks applying a proposal if a prerequisite would be due after a task that depends on it.
- Confirmed timed appointments that overlap are warnings because two people could attend them separately. A cleaner starting before a mover ends is also a warning; verify whether it is move-out cleaning. A mover booked on a different date from moving day is flagged for review.
- Confirmed provider prices and paid ticket totals are added in the move's currency. Over-budget amounts and missing prices are visible warnings. You can still approve task dates after reading them; MoveWell does not alter real prices or payments.
- Local AI does not see your full street addresses, account details or API keys. It cannot bypass the Python checks or write approved dates directly.
- Calendar events continue to sync from saved move dates and booking times. Approving a task-date review does not create or modify an external booking.

No dataset, new API key or service account is required for week 11. The existing local Ollama model is optional; the built-in review works without it.
