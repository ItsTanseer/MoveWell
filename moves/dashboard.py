"""Pure presentation calculations: no external calls or writes."""
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from .planning import local_today

FILTERS = [('all', 'All tasks'), ('ready', 'Ready to act'), ('overdue', 'Overdue'), ('blocked', 'Blocked'),
           ('planned', 'Planned'), ('waiting', 'Waiting'), ('quoted', 'Quoted'),
           ('selected', 'Selected'), ('confirmed', 'Confirmed'), ('completed', 'Completed')]


def dashboard_summary(move, tasks):
    today = local_today(move)
    active = sorted((task for task in tasks if not task.is_archived), key=lambda task: (task.due_date or date.max, task.pk))
    for task in active:
        task.blockers = [parent for parent in task.dependencies.all() if not parent.is_archived and parent.status != 'completed']
        task.overdue = bool(task.due_date and task.due_date < today and task.status != 'completed')
        task.ready = task.status != 'completed' and not task.blockers
    remaining = [task for task in active if task.status != 'completed']
    next_task = next((task for task in remaining if task.ready), None)
    if next_task:
        action = {'waiting': 'Follow up on', 'quoted': 'Review the quote for', 'selected': 'Confirm arrangements for',
                  'confirmed': 'Prepare to carry out'}.get(next_task.status, 'Work on')
        next_reason = 'Overdue — address this first.' if next_task.overdue else ('Due today.' if next_task.due_date == today else 'Its prerequisites are clear.')
    else:
        action, next_reason = '', ''
    estimated = [task for task in active if task.estimated_cost is not None]
    matching = [task for task in estimated if task.estimate_currency == move.currency]
    total = sum((task.estimated_cost for task in matching), Decimal('0.00'))
    counts = Counter(task.status for task in active)
    return {
        'active_tasks': active, 'next_task': next_task, 'next_action': action, 'next_reason': next_reason,
        'all_blocked': bool(remaining) and next_task is None,
        'completed_count': counts['completed'], 'task_count': len(active),
        'progress': round(100 * counts['completed'] / len(active)) if active else 0,
        'overdue_count': sum(task.overdue for task in active),
        'blocked_count': sum(bool(task.blockers) and task.status != 'completed' for task in active),
        'due_soon_count': sum(task.status != 'completed' and task.due_date is not None and today <= task.due_date <= today + timedelta(days=7) for task in active),
        'state_counts': [{'label': label, 'count': counts[value]} for value, label in FILTERS[4:]],
        'budget_estimated': total, 'budget_remaining': move.budget - total,
        'budget_over': max(Decimal('0.00'), total - move.budget),
        'budget_missing': len(active) - len(estimated), 'budget_mismatched': len(estimated) - len(matching),
        'budget_confirmed_estimates': sum((task.estimated_cost for task in matching if task.status in ('confirmed', 'completed')), Decimal('0.00')),
    }


def filtered_timeline(tasks, selected):
    if selected == 'ready':
        tasks = [task for task in tasks if task.ready]
    elif selected == 'blocked':
        tasks = [task for task in tasks if task.blockers and task.status != 'completed']
    elif selected == 'overdue':
        tasks = [task for task in tasks if task.overdue]
    elif selected != 'all':
        tasks = [task for task in tasks if task.status == selected]
    return tasks
