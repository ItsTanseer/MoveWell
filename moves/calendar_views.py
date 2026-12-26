"""User-facing appointments and Google Calendar connection."""
import hmac
import secrets
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .calendar_api import (SCOPE, CalendarError, authorization_url, configured,
                           encrypt_token, sync_move, sync_one_if_connected, token_exchange)
from .appointments import reconcile_move_day
from .models import Appointment, CalendarConnection, Move


class AppointmentForm(forms.ModelForm):
    starts_at = forms.DateTimeField(label='Starts',
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        input_formats=['%Y-%m-%dT%H:%M'])
    ends_at = forms.DateTimeField(label='Ends',
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        input_formats=['%Y-%m-%dT%H:%M'])

    class Meta:
        model = Appointment
        fields = ['title', 'starts_at', 'ends_at', 'confirmed', 'booking_reference']
        labels = {'confirmed': 'Confirmed by the other party'}


@login_required
@never_cache
def calendar_home(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    reconcile_move_day(move)
    return render(request, 'moves/calendar.html', {
        'move': move, 'appointments': move.appointments.select_related('provider', 'travel_booking').exclude(
            travel_booking__isnull=False, confirmed=False, external_event_id='', sync_error='').order_by('starts_at'),
        'calendar_configured': configured(),
        'connected': CalendarConnection.objects.filter(owner=request.user).exists(),
    })


@login_required
@never_cache
def appointment_edit(request, pk, appointment_id=None):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    appointment = (get_object_or_404(Appointment, pk=appointment_id, move=move,
                                    provider__isnull=True, travel_booking__isnull=True, is_move_day=False)
                   if appointment_id else Appointment(move=move))
    with timezone.override(ZoneInfo(move.timezone)):
        start = timezone.make_aware(datetime.combine(move.move_date, time(hour=9)), ZoneInfo(move.timezone))
        form = AppointmentForm(request.POST if request.method == 'POST' else None, instance=appointment,
                               initial={'starts_at': start, 'ends_at': start + timedelta(hours=1)} if not appointment_id else None)
        if request.method == 'POST' and form.is_valid():
            form.save()
            Move.objects.filter(pk=move.pk).update(replan_pending=True)
            result = sync_one_if_connected(appointment)
            messages.success(request, 'Appointment saved.' if result != 'failed'
                             else 'Appointment saved locally. Google Calendar sync failed; use Sync now to retry.')
            return redirect('move_calendar', pk=pk)
        return render(request, 'moves/appointment_form.html', {'move': move, 'form': form, 'appointment': appointment})


@login_required
@require_GET
def google_connect(request, pk):
    get_object_or_404(Move, pk=pk, owner=request.user)
    if not configured():
        messages.error(request, 'Google Calendar is not configured by the project owner yet.')
        return redirect('move_calendar', pk=pk)
    state = secrets.token_urlsafe(32)
    request.session['calendar_oauth'] = {'state': state, 'owner': request.user.pk,
                                         'move': pk, 'created': timezone.now().timestamp()}
    return redirect(authorization_url(state))


@login_required
@require_GET
@never_cache
def google_callback(request):
    pending = request.session.pop('calendar_oauth', None)
    state = request.GET.get('state', '')
    if (not pending or not state or not hmac.compare_digest(state, pending.get('state', ''))
            or pending.get('owner') != request.user.pk
            or timezone.now().timestamp() - pending.get('created', 0) > 600):
        return HttpResponseBadRequest('Calendar connection expired or did not match. Start again from your move.')
    pk = pending['move']
    get_object_or_404(Move, pk=pk, owner=request.user)
    if request.GET.get('error'):
        messages.error(request, 'Google Calendar connection was canceled or denied.')
        return redirect('move_calendar', pk=pk)
    code = request.GET.get('code', '')
    if not code or len(code) > 4096:
        return HttpResponseBadRequest('Google did not return a valid authorization code.')
    try:
        result = token_exchange({'code': code, 'client_id': settings.GOOGLE_CALENDAR_CLIENT_ID,
                                 'client_secret': settings.GOOGLE_CALENDAR_CLIENT_SECRET,
                                 'redirect_uri': settings.GOOGLE_CALENDAR_REDIRECT_URI,
                                 'grant_type': 'authorization_code'})
        if result.get('scope') and SCOPE not in str(result['scope']).split():
            raise CalendarError('Calendar permission was not granted. Connect again and allow event access.')
        refresh = result.get('refresh_token')
        old = CalendarConnection.objects.filter(owner=request.user).first()
        if not refresh and not old:
            raise CalendarError('Google did not return ongoing access. Connect again and approve access.')
        if refresh:
            CalendarConnection.objects.update_or_create(owner=request.user,
                defaults={'encrypted_refresh_token': encrypt_token(refresh)})
        failed = 0
        for move in request.user.moves.all():
            reconcile_move_day(move)
            failed += sync_move(move, force=True)['failed']
    except CalendarError as exc:
        messages.error(request, str(exc))
        return redirect('move_calendar', pk=pk)
    if failed:
        messages.warning(request, f'Google Calendar connected, but {failed} event(s) could not sync. Review the errors and use Sync now to retry.')
    else:
        messages.success(request, 'Google Calendar connected. Confirmed appointments were synced.')
    return redirect('move_calendar', pk=pk)


@login_required
@require_POST
def google_disconnect(request, pk):
    get_object_or_404(Move, pk=pk, owner=request.user)
    CalendarConnection.objects.filter(owner=request.user).delete()
    messages.success(request, 'Google Calendar disconnected. Existing events remain on Google Calendar.')
    return redirect('move_calendar', pk=pk)


@login_required
@require_POST
def calendar_sync(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    reconcile_move_day(move)
    try:
        counts = sync_move(move, force=True)
    except CalendarError as exc:
        messages.error(request, str(exc))
    else:
        if counts['failed']:
            messages.warning(request, f"{counts['failed']} event(s) could not sync. Review the errors below and try again.")
        else:
            messages.success(request, f"Calendar updated: {counts['saved']} saved, {counts['removed']} removed, {counts['unchanged']} unchanged.")
    return redirect('move_calendar', pk=pk)
