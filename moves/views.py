from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib import messages
from django.shortcuts import render,redirect,get_object_or_404
from .models import Move
from .forms import MoveForm
from .appointments import reconcile_move_day
from .calendar_api import sync_one_if_connected
from .task_views import task_context
from django.db import transaction
from .dashboard import dashboard_summary
def register(request):
    if request.user.is_authenticated: return redirect('dashboard')
    form=UserCreationForm(request.POST or None)
    if request.method=='POST' and form.is_valid():
        user=form.save(); login(request,user); return redirect('dashboard')
    return render(request,'registration/register.html',{'form':form})
@login_required
def dashboard(request):
    moves = list(Move.objects.filter(owner=request.user).prefetch_related('tasks__dependencies'))
    for move in moves:
        move.overview = dashboard_summary(move, list(move.tasks.all()))
    return render(request,'moves/dashboard.html',{'moves':moves})
@login_required
def detail(request,pk):
    return render(request,'moves/detail.html',task_context(get_object_or_404(Move,pk=pk,owner=request.user)))
@login_required
@transaction.atomic
def edit_move(request,pk=None):
    move=get_object_or_404(Move.objects.select_for_update(),pk=pk,owner=request.user) if pk else Move(owner=request.user)
    had_plan = bool(move.pk and move.tasks.exists())
    form=MoveForm(request.POST or None,instance=move)
    if request.method=='POST' and form.is_valid():
        move=form.save()
        if had_plan:
            Move.objects.filter(pk=move.pk).update(replan_pending=True)
        appointment=reconcile_move_day(move)
        if sync_one_if_connected(appointment)=='failed':
            messages.warning(request,'Move saved, but Google Calendar could not update. Use Sync now on your calendar page.')
        messages.success(request,'Your move has been saved.'); return redirect('move_detail',pk=move.pk)
    return render(request,'moves/form.html',{'form':form,'editing':bool(pk),'move':move})
