from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.utils import timezone
from zoneinfo import ZoneInfo

from .models import Move, Provider
from .places import PLACE_ID, PlacesError, provider_details, search_providers
from .provider_forms import BookingForm, ProviderForm, ProviderSearchForm
from .appointments import reconcile_provider
from .calendar_api import sync_one_if_connected

TOKEN_SALT = 'movewell.provider-shortlist.v1'


@login_required
def providers(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    return render(request, 'moves/providers.html', {'move': move,
        'providers': move.providers.filter(is_archived=False),
        'archived_providers': move.providers.filter(is_archived=True),
        'places_configured': bool(settings.GOOGLE_PLACES_API_KEY)})


@login_required
@never_cache
def search(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    form = ProviderSearchForm(request.POST if request.method == 'POST' else None,
                              initial={'location': move.origin[:160]})
    results, searched = [], False
    if request.method == 'POST' and form.is_valid():
        try:
            results = search_providers(form.cleaned_data['service_type'], form.cleaned_data['location'])
            saved = set(move.providers.filter(service_type=form.cleaned_data['service_type'], is_archived=False).values_list('place_id', flat=True))
            for result in results:
                # Only exempt place ID + app-owned routing data goes in the token.
                result['token'] = signing.dumps({'move': move.pk, 'owner': request.user.pk,
                    'service': form.cleaned_data['service_type'], 'place': result['place_id'],
                    'name': result['name']}, salt=TOKEN_SALT)
                result['saved'] = result['place_id'] in saved
            searched = True
        except PlacesError as exc:
            form.add_error(None, str(exc))
    return render(request, 'moves/provider_search.html', {'move': move, 'form': form, 'results': results,
        'searched': searched, 'places_configured': bool(settings.GOOGLE_PLACES_API_KEY)})


@login_required
@require_POST
@transaction.atomic
def shortlist(request, pk):
    move = get_object_or_404(Move.objects.select_for_update(), pk=pk, owner=request.user)
    token = request.POST.get('token', '')
    try:
        if len(token) > 4096:
            raise ValueError()
        data = signing.loads(token, salt=TOKEN_SALT, max_age=600)
        if (data.get('move') != move.pk or data.get('owner') != request.user.pk or
            data.get('service') not in {key for key, _ in Provider.SERVICES if key != 'other'} or not PLACE_ID.fullmatch(data.get('place', '')) or
            not isinstance(data.get('name'),str) or not 1 <= len(data['name'].strip()) <= 200):
            raise ValueError()
    except (signing.BadSignature, ValueError, TypeError, AttributeError):
        return HttpResponseBadRequest('This search result expired or is invalid. Run the provider search again.')
    provider, created = Provider.objects.get_or_create(move=move, place_id=data['place'], service_type=data['service'],
                                                        defaults={'source': 'google_places', 'name': data.get('name','')[:200]})
    if provider.is_archived:
        provider.is_archived = False
        provider.save(update_fields=['is_archived'])
    messages.success(request, 'Provider added to your shortlist. You can add your own label and notes.' if created else 'This provider is already saved; no duplicate was added.')
    return redirect('provider_list', pk=pk)


@login_required
@transaction.atomic
def edit(request, pk, provider_id=None):
    move = get_object_or_404(Move.objects.select_for_update(), pk=pk, owner=request.user)
    provider = get_object_or_404(Provider, pk=provider_id, move=move) if provider_id else Provider(move=move)
    form = ProviderForm(request.POST if request.method == 'POST' else None, instance=provider, move=move)
    if request.method == 'POST' and form.is_valid():
        form.save()
        appointment = reconcile_provider(provider)
        Move.objects.filter(pk=move.pk).update(replan_pending=True)
        if appointment and sync_one_if_connected(appointment) == 'failed':
            messages.warning(request, 'The provider was saved, but Google Calendar could not update. Use Sync now on your calendar page.')
        messages.success(request, 'Provider details saved.' if provider.booking_status == 'confirmed'
                         else 'Provider saved to your shortlist. No booking has been made.')
        return redirect('provider_list', pk=pk)
    return render(request, 'moves/provider_form.html', {'move': move, 'provider': provider, 'form': form})


@login_required
@require_POST
@never_cache
def live_details(request, pk, provider_id):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    provider = get_object_or_404(Provider, pk=provider_id, move=move, source='google_places')
    details, error = None, ''
    try:
        details = provider_details(provider.place_id, include_contact=True)
        if not provider.name and details.get('name'):
            provider.name = details['name'][:200]
            provider.save(update_fields=['name'])
    except PlacesError as exc:
        error = str(exc)
    template = 'moves/_provider_live.html' if request.headers.get('HX-Request') == 'true' else 'moves/provider_live.html'
    return render(request, template, {'move': move, 'provider': provider, 'details': details, 'error': error})


@login_required
@require_POST
def archive(request, pk, provider_id):
    provider = get_object_or_404(Provider, pk=provider_id, move_id=pk, move__owner=request.user)
    action = request.POST.get('action')
    if action not in ('archive', 'restore'):
        return HttpResponseBadRequest('Choose archive or restore.')
    provider.is_archived = action == 'archive'
    provider.save(update_fields=['is_archived'])
    appointment = reconcile_provider(provider)
    Move.objects.filter(pk=provider.move_id).update(replan_pending=True)
    if appointment and sync_one_if_connected(appointment) == 'failed':
        messages.warning(request, 'The provider was archived, but Google Calendar could not update. Use Sync now on your calendar page.')
    messages.success(request, 'Provider archived.' if provider.is_archived else 'Provider restored.')
    return redirect('provider_list', pk=pk)


@login_required
def booking(request, pk, provider_id):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    provider = get_object_or_404(Provider, pk=provider_id, move=move, is_archived=False)
    with timezone.override(ZoneInfo(move.timezone)):
        form = BookingForm(request.POST if request.method == 'POST' else None, instance=provider, move=move)
        if request.method == 'POST' and form.is_valid():
            form.save()
            appointment = reconcile_provider(provider)
            Move.objects.filter(pk=move.pk).update(replan_pending=True)
            if appointment and sync_one_if_connected(appointment) == 'failed':
                messages.warning(request, 'Booking progress was saved, but Google Calendar could not update. Use Sync now on your calendar page.')
            messages.success(request, 'Booking progress saved. A provider is confirmed only when you record their confirmation.')
            return redirect('provider_list', pk=pk)
        return render(request, 'moves/provider_booking.html', {'move': move, 'provider': provider, 'form': form})
