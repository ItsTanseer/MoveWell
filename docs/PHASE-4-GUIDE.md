# Phase 4 — dashboard, timeline, budget and next action

Project: `D:\Projects\Moving Coordinator Agent`.

## What is ready

The move detail page now includes a next-action panel, budget summary, attention counts, task-state counts, and a timeline grouped by due date. Filters show ready, overdue, blocked or particular-status tasks. Updating a task with HTMX refreshes these panels together. The home dashboard also shows each move's completion count, overdue count, next task and known estimates.

No API key, AI model or dataset is required for these dashboard features. Your existing tasks and account remain in the same PostgreSQL database.

## 1. Open the updated app

If the app is already running, refresh http://127.0.0.1:8000/ and open your move. Otherwise open Docker Desktop, then run in PowerShell:

```powershell
Set-Location 'D:\Projects\Moving Coordinator Agent'
docker compose up -d --wait
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Keep the terminal open. Sign in using your existing account. Scroll below the move details to see the new dashboard panels. Ollama is needed only if you also generate an AI-assisted plan.

## 2. Read the next action

The panel selects the earliest-due unfinished task whose prerequisites are completed or archived. Tasks with no date come after dated tasks. Completed and archived tasks are not suggested.

Its instruction changes with task status:

| Status | Next-action wording |
| --- | --- |
| Planned | Work on the task |
| Waiting | Follow up |
| Quoted | Review the quote |
| Selected | Confirm arrangements |
| Confirmed | Prepare to carry out the work |

Overdue suggestions are highlighted. If every remaining task is blocked, the panel asks you to review prerequisites. If everything active is complete, it says so. These are rule-based dashboard suggestions; no AI request or provider communication happens when you view the panel.

## 3. Use the timeline

1. Find **Timeline filter** above the task cards.
2. Choose **All tasks**, **Ready to act**, **Overdue**, **Blocked**, or a status.
3. Click **Apply filter**.
4. Check the date headings above each group. Undated tasks are grouped last under **No date set**.

**Ready** means unfinished with no unfinished active prerequisite. **Blocked** means at least one unfinished active prerequisite exists. **Overdue** means the due date is earlier than today in the move's timezone and the task is not completed. A task can be both overdue and blocked.

Counts, progress and budget always cover all active tasks, even when the timeline is filtered. An empty filtered view does not mean your tasks were deleted. Choose **All tasks** to see them again.

## 4. Add a cost estimate

1. Click **Edit task** on a task representing an expense, such as vehicle hire.
2. In **Estimated cost**, enter a nonnegative amount, for example `3000`.
3. Select its **Estimate currency**, for example `INR`.
4. Click **Save task**.
5. Return to the budget panel. The known estimates and remaining budget update.

Do not add the same expense to several subtasks. For example, put a mover's total on one task, rather than on both Request mover quotes and Confirm movers.

| Budget field | Meaning |
| --- | --- |
| Move budget | The budget you entered in Edit move |
| Known task estimates | Sum of non-archived task estimates in the move's currency |
| Remaining after estimates | Move budget minus known estimates; can be negative |
| Tasks without an estimate | Unknown costs, not assumed free |
| Another-currency warning | Estimates excluded because their currency differs from the move's currency |

Leave an unknown amount blank. Enter `0` for a task you explicitly expect to cost nothing. Estimates allow two decimal places. Negative amounts and an amount without a currency are rejected.

These are your planning estimates, **not received quotes, confirmed prices or payments**. This phase does not extract prices from documents or convert currencies. If you change the move currency, old estimates keep their original currency and are excluded until you review them.

## 5. Check progress and attention counts

1. Set an eligible task to **Completed** and click **Update**.
2. Confirm the completion percentage and next-action panel change.
3. Review the **overdue**, **due within 7 days** and **blocked** counts.
4. Try the Waiting, Quoted, Selected and Confirmed states on suitable tasks. These record your own progress; they do not perform the corresponding outside action.

Changing a status or editing an estimate protects that task from future plan regeneration, just like other manual edits. Its due date will also remain your responsibility if the move date later changes.

## 6. Archive behavior

Archiving a task removes it from active progress, budget totals and attention counts. It also stops blocking dependents. Restore it from **Archived tasks** to bring it back. Restoring a cost-bearing task includes its estimate again.

## 7. Manual acceptance walkthrough

Use a disposable demo move if you do not want to alter your real plan:

1. Create a move with a budget of `10000 INR` and generate a built-in plan.
2. Add a custom task named `Vehicle estimate`, cost `3000`, currency `INR`.
3. Confirm the known-estimate total is `3000` and remaining amount is `7000`.
4. Add another task with cost `8000 INR`. Confirm the budget warning says estimates exceed budget by `1000`.
5. Archive the second task. Confirm the total returns to `3000`.
6. Leave a task's amount blank and verify it is counted as missing an estimate. Give another task a zero estimate and verify it is not counted as missing.
7. Give a task an estimate in USD. Confirm it is excluded and a currency warning appears.
8. Complete Inventory and verify that the prerequisite warning for packing supplies clears.
9. Apply the Completed filter, then return to All tasks.
10. Open the main dashboard and confirm its move card shows updated progress and estimates.

## 8. What you still need to do

Enter estimates only where useful and keep task statuses current. No account setup beyond your existing login is required. If panels appear unchanged, restart Django from the D: folder and refresh the page. If a column is missing, run `manage.py migrate` and restart.

The **shortlisted providers** link opens the week-5 feature. See [Phase 5](PHASE-5-GUIDE.md).
