"""Private preview and approval pages for changes to an existing move plan."""
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Move, ReplanDraft
from .replanning import ReplanError, apply_replan, create_replan_draft, snapshot


class ReplanForm(forms.Form):
    engine = forms.ChoiceField(label='Review method', choices=[
        ('local_ai', 'AI explanation'),
        ('built_in', 'Instant review'),
    ])


@login_required
def replan_start(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    form = ReplanForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        try:
            draft = create_replan_draft(move, form.cleaned_data['engine'])
        except ReplanError as exc:
            form.add_error(None, str(exc))
        else:
            return redirect('replan_preview', pk=pk, draft_id=draft.pk)
    return render(request, 'moves/replan_start.html', {'move': move, 'form': form})


@login_required
def replan_preview(request, pk, draft_id):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    draft = get_object_or_404(ReplanDraft, pk=draft_id, move=move)
    stale = not draft.applied_at and draft.snapshot != snapshot(move)
    expired = draft.created_at < timezone.now() - timedelta(hours=24)
    return render(request, 'moves/replan_preview.html', {
        'move': move, 'draft': draft, 'plan': draft.data,
        'stale': stale, 'expired': expired,
        'can_apply': not (stale or expired or draft.applied_at or draft.data['blockers']),
    })


@login_required
@require_POST
def replan_apply(request, pk, draft_id):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    get_object_or_404(ReplanDraft, pk=draft_id, move=move)
    try:
        applied = apply_replan(move.pk, draft_id, request.user)
    except ReplanError as exc:
        messages.error(request, str(exc))
        return redirect('replan_preview', pk=pk, draft_id=draft_id)
    messages.success(request, 'Revised task dates saved. Your bookings were not changed.' if applied
                     else 'This review was already applied; no dates were changed again.')
    return redirect('move_detail', pk=pk)
