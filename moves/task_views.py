"""Owner-scoped plan review and task management."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils import timezone
from decimal import Decimal

from .forms import GeneratePlanForm, TaskForm, TaskStatusForm
from .models import Move, PlanDraft, Task
from .planning import Plan, PlanningError, apply_draft, create_draft, facts, local_today, scheduled_date
from .dashboard import FILTERS, dashboard_summary, filtered_timeline


def task_context(move, selected='all'):
    tasks = list(move.tasks.prefetch_related('dependencies').all())
    selected = selected if selected in dict(FILTERS) else 'all'
    summary = dashboard_summary(move, tasks)
    provider_spending = sum((provider.agreed_price for provider in move.providers.filter(
        is_archived=False, booking_status='confirmed') if provider.agreed_price is not None), Decimal('0.00'))
    ticket_spending = sum((trip.paid_amount for trip in move.travel_bookings.filter(
        is_archived=False, status='confirmed') if trip.paid_amount is not None), Decimal('0.00'))
    return {'move': move, 'tasks': filtered_timeline(summary['active_tasks'], selected), 'archived_tasks': [t for t in tasks if t.is_archived],
            'status_choices': Task._meta.get_field('status').choices,
            'plan_stale': move.plan_snapshot is not None and move.plan_snapshot != facts(move),
            **summary, 'task_filter': selected, 'task_filters': FILTERS,
            'provider_count': move.providers.filter(is_archived=False).count(),
            'committed_spending': provider_spending + ticket_spending,
            'remaining_after_bookings': move.budget - provider_spending - ticket_spending,
            'upcoming_appointments': move.appointments.filter(confirmed=True, ends_at__gte=timezone.now()).order_by('starts_at')[:3]}


@login_required
def timeline(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    context = task_context(move, request.GET.get('filter', 'all'))
    template = 'moves/_tasks.html' if request.headers.get('HX-Request') == 'true' else 'moves/detail.html'
    return render(request, template, context)


@login_required
def generate_plan(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    form = GeneratePlanForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        try:
            draft = create_draft(move, form.cleaned_data['engine'])
        except PlanningError as exc:
            form.add_error(None, str(exc))
        else:
            return redirect('plan_preview', pk=move.pk, draft_id=draft.pk)
    return render(request, 'moves/plan_generate.html', {'move': move, 'form': form})


@login_required
def plan_preview(request, pk, draft_id):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    draft = get_object_or_404(PlanDraft, pk=draft_id, move=move)
    plan = Plan.model_validate(draft.data)
    existing = {task.plan_key: task for task in move.tasks.exclude(plan_key=None)}
    rows = []
    for item in plan.tasks:
        task = existing.get(item.key)
        protected = task and (task.is_customized or task.is_archived or task.status != 'planned')
        rows.append({'task': item, 'date': scheduled_date(move, item.offset), 'protected': protected,
                     'dependencies': [t.title for t in plan.tasks if t.key in item.dependencies]})
    return render(request, 'moves/plan_preview.html', {'move': move, 'draft': draft, 'plan': plan, 'rows': rows})


@login_required
@require_POST
def save_plan(request, pk, draft_id):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    get_object_or_404(PlanDraft, pk=draft_id, move=move)
    try:
        saved = apply_draft(move.pk, draft_id, request.user)
    except PlanningError as exc:
        messages.error(request, str(exc))
        return redirect('plan_generate', pk=pk)
    messages.success(request, 'Your plan is saved. Review the checklist below.' if saved else 'This preview was already saved; no duplicate tasks were added.')
    return redirect('move_detail', pk=pk)


@login_required
@transaction.atomic
def edit_task(request, pk, task_id=None):
    move = get_object_or_404(Move.objects.select_for_update(), pk=pk, owner=request.user)
    task = get_object_or_404(Task, pk=task_id, move=move) if task_id else Task(move=move)
    form = TaskForm(request.POST if request.method == 'POST' else None, instance=task, move=move)
    if request.method == 'POST' and form.is_valid():
        task = form.save(commit=False)
        task.is_customized = True
        task.save()
        form.save_m2m()
        Move.objects.filter(pk=move.pk).update(replan_pending=True)
        messages.success(request, 'Task saved. Future plan generation will preserve your changes.')
        return redirect('move_detail', pk=pk)
    return render(request, 'moves/task_form.html', {'move': move, 'task': task, 'form': form})


def task_response(request, move, notice):
    if request.headers.get('HX-Request') == 'true':
        return render(request, 'moves/_tasks.html', {**task_context(move, request.POST.get('filter', 'all')), 'task_notice': notice})
    messages.info(request, notice)
    return redirect('move_detail', pk=move.pk)


@login_required
@require_POST
@transaction.atomic
def task_status(request, pk, task_id):
    move = get_object_or_404(Move.objects.select_for_update(), pk=pk, owner=request.user)
    task = get_object_or_404(Task, pk=task_id, move=move, is_archived=False)
    form = TaskStatusForm(request.POST)
    if not form.is_valid():
        return task_response(request, move, 'Choose a valid task status.')
    status = form.cleaned_data['status']
    if status == 'completed' and task.dependencies.filter(is_archived=False).exclude(status='completed').exists():
        return task_response(request, move, 'Complete or archive the prerequisite tasks first.')
    task.status = status
    task.is_customized = True
    task.save(update_fields=['status', 'is_customized'])
    return task_response(request, move, 'Task status updated. This records your progress; it does not contact or book a provider.')


@login_required
@require_POST
@transaction.atomic
def task_archive(request, pk, task_id):
    move = get_object_or_404(Move.objects.select_for_update(), pk=pk, owner=request.user)
    task = get_object_or_404(Task, pk=task_id, move=move)
    action = request.POST.get('action')
    if action not in ('archive', 'restore'):
        return task_response(request, move, 'Choose archive or restore.')
    task.is_archived = action == 'archive'
    task.is_customized = True
    task.save(update_fields=['is_archived', 'is_customized'])
    return task_response(request, move, 'Task archived. It no longer blocks dependent tasks.' if task.is_archived else 'Task restored. Check any dependent tasks you already completed.')
