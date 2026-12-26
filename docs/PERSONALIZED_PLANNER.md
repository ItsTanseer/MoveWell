# Personalized planning

Choose **AI suggestions** when generating or refreshing a plan. Keep Ollama running with the model configured in your existing environment. No new API key, dataset, or migration is required.

Add special requirements to the move's access notes. The model proposes additional tasks from that text; there are no item-specific keyword lists. Each addition cites an excerpt of the notes and is placed between existing tasks. Python checks references, dependency cycles, dates, duplicate titles, and whether the cited excerpt exists. This does not guarantee that every model suggestion is useful: review the preview before saving.

Home size adjusts the suggested packing lead time even with the instant checklist. These are estimates, not an inventory-based duration calculation. Budget appears in inventory planning instructions and is available to the model; prices are not fabricated. Full street addresses are excluded from the local model request, so route-specific planning is not implemented here.

If the model is unavailable or returns invalid output, the preview explicitly says that personalization failed. The instant checklist does not interpret access notes.

To check the change, create two moves with different home sizes and compare packing dates far enough before moving day. Add an unusual access requirement, generate with AI, and check the additional task's “Based on your notes” text. Save only after reviewing it. Manual tasks and customized tasks remain protected when refreshing. Existing tasks are not deleted automatically; archive old personalized tasks if the requirement no longer applies.
