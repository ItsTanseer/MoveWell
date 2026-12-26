"""User-owned travel planning and external booking handoff."""
from datetime import datetime
from zoneinfo import ZoneInfo
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.cache import never_cache

from .models import Move, TravelBooking
from .appointments import reconcile_travel
from .calendar_api import sync_one_if_connected
from .kiwi_search import search_kiwi_flights
from .travel_search import TravelSearchError, cached, city_from_address, railcore, search_flights, search_trains, serpapi, station_details


def active_flight_provider():
    configured = settings.FLIGHT_SEARCH_PROVIDER
    if configured == 'auto':
        return 'serpapi' if settings.SERPAPI_API_KEY else 'kiwi'
    return configured if configured in ('kiwi', 'serpapi') else 'kiwi'


class TravelBookingForm(forms.ModelForm):
    departure_time = forms.TimeField(required=False, label='Departure time (optional)',
        widget=forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
        input_formats=['%H:%M'])
    arrival_date = forms.DateField(required=False, label='Arrival date (if different)',
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    arrival_time = forms.TimeField(required=False, label='Arrival time (optional)',
        widget=forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
        input_formats=['%H:%M'])

    class Meta:
        model = TravelBooking
        fields = ['mode', 'origin', 'destination', 'travel_date', 'departure_time', 'arrival_date',
                  'arrival_time', 'passengers', 'status', 'booking_site', 'booking_reference',
                  'paid_amount', 'notes']
        widgets = {'travel_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
                   'notes': forms.Textarea(attrs={'rows': 3})}
        labels = {'origin': 'From city or station / airport', 'destination': 'To city or station / airport',
                  'booking_site': 'Website where you booked (optional)', 'booking_reference': 'PNR or booking reference',
                  'paid_amount': 'Ticket total paid (optional)'}

    def __init__(self, *args, move, **kwargs):
        super().__init__(*args, **kwargs)
        self.move = move
        self.fields['paid_amount'].label += f' ({move.currency})'
        self.fields['passengers'].widget.attrs.update({'min': 1, 'max': 20})
        local = ZoneInfo(move.timezone)
        if self.instance.departure_at:
            self.fields['departure_time'].initial = self.instance.departure_at.astimezone(local).time().replace(tzinfo=None)
        if self.instance.arrival_at:
            arrival = self.instance.arrival_at.astimezone(local)
            self.fields['arrival_time'].initial = arrival.time().replace(tzinfo=None)
            if arrival.date() != self.instance.travel_date:
                self.fields['arrival_date'].initial = arrival.date()
        self.fields['travel_date'].help_text = 'The day you board the train or flight. Moving day is tracked separately.'
        self.fields['departure_time'].help_text = 'Add both departure and arrival times to put this ticket on your calendar.'
        self.fields['arrival_date'].help_text = 'Leave blank when you arrive on the travel date.'

    def clean_passengers(self):
        value = self.cleaned_data['passengers']
        if value > 20:
            raise forms.ValidationError('Use 20 or fewer travelers per record.')
        return value

    def clean(self):
        data = super().clean()
        travel_date = data.get('travel_date')
        departure_time = data.get('departure_time')
        arrival_time = data.get('arrival_time')
        arrival_date = data.get('arrival_date')
        if arrival_time and not departure_time:
            self.add_error('departure_time', 'Enter the departure time first.')
        if arrival_date and not arrival_time:
            self.add_error('arrival_date', 'Enter the arrival time too.')
        if not travel_date or self.errors:
            return data
        local = ZoneInfo(self.move.timezone)
        departure = (timezone.make_aware(datetime.combine(travel_date, departure_time), local)
                     if departure_time else None)
        arrival = (timezone.make_aware(datetime.combine(arrival_date or travel_date, arrival_time), local)
                   if arrival_time else None)
        if arrival and departure and arrival <= departure:
            self.add_error('arrival_date', 'Arrival must be after departure. Choose the next date for an overnight journey.')
            return data
        self.instance.departure_at = departure
        self.instance.arrival_at = arrival
        return data


class JourneySearchForm(forms.Form):
    travel_date = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    passengers = forms.IntegerField(min_value=1, max_value=9, initial=1)
    earliest = forms.IntegerField(min_value=0, max_value=23, initial=0, label='Earliest departure hour')
    latest = forms.IntegerField(min_value=0, max_value=23, initial=23, label='Latest departure hour')

    def __init__(self, *args, today=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.today = today or timezone.localdate()

    def clean_travel_date(self):
        travel_date = self.cleaned_data['travel_date']
        if travel_date < self.today:
            raise forms.ValidationError('Choose today or a future travel date.')
        return travel_date

    def clean(self):
        data = super().clean()
        if data.get('earliest') is not None and data.get('latest') is not None and data['earliest'] > data['latest']:
            self.add_error('latest', 'Latest hour must be after earliest hour.')
        return data


class RailSearchForm(JourneySearchForm):
    field_order = ['origin', 'origin_code', 'destination', 'destination_code',
                   'travel_date', 'passengers', 'train_class', 'earliest', 'latest']
    origin = forms.CharField(max_length=120, label='From station',
                             widget=forms.TextInput(attrs={'autocomplete': 'off'}))
    origin_code = forms.CharField(max_length=5, widget=forms.HiddenInput)
    destination = forms.CharField(max_length=120, label='To station',
                                  widget=forms.TextInput(attrs={'autocomplete': 'off'}))
    destination_code = forms.CharField(max_length=5, widget=forms.HiddenInput)
    train_class = forms.ChoiceField(label='Show trains with this class', choices=[('any', 'All classes'),
        ('SL', 'Sleeper'), ('3A', 'AC 3-tier'), ('3E', 'AC 3-tier economy'),
        ('2A', 'AC 2-tier'), ('1A', 'AC first class'), ('2S', 'Second sitting'),
        ('CC', 'Chair car'), ('EC', 'Executive chair')], required=False)

    def clean(self):
        data = super().clean()
        for field in ('origin', 'destination'):
            code = data.get(field + '_code', '')
            if not re.fullmatch(r'[A-Z0-9]{2,5}', code):
                self.add_error(field, 'Choose a station from the suggestions.')
            elif not data.get(field, '').strip().endswith(f'({code})'):
                self.add_error(field, 'Choose the station again after changing its name.')
        if data.get('origin_code') and data.get('origin_code') == data.get('destination_code'):
            self.add_error('destination', 'Choose a different destination station.')
        return data


class FlightSearchForm(JourneySearchForm):
    field_order = ['origin', 'destination', 'travel_date', 'passengers',
                   'cabin', 'stops', 'earliest', 'latest']
    origin = forms.CharField(max_length=100, label='From city or airport code')
    destination = forms.CharField(max_length=100, label='To city or airport code')
    cabin = forms.ChoiceField(choices=[('1', 'Economy'), ('2', 'Premium economy'),
                                       ('3', 'Business'), ('4', 'First')], required=False)
    stops = forms.ChoiceField(choices=[('0', 'Any stops'), ('1', 'Nonstop only'),
                                       ('2', 'At most one stop')], required=False)

    def clean(self):
        data = super().clean()
        if data.get('origin', '').strip().casefold() == data.get('destination', '').strip().casefold():
            self.add_error('destination', 'Choose a different destination.')
        return data


def station_query(text):
    text = text.strip()
    if text.casefold().startswith('kanya'):
        return 'kanniya' + text[5:]
    return text


@login_required
@require_GET
def station_suggestions(request, pk):
    get_object_or_404(Move, pk=pk, owner=request.user)
    query = request.GET.get('q', '').strip()[:80]
    if len(query) < 3:
        return JsonResponse({'results': []})
    query = station_query(query)
    try:
        data = cached('station_suggestions', [query.casefold()],
                      lambda: railcore('stations/search', {'q': query, 'limit': 8}), 7 * 86400)
    except TravelSearchError as exc:
        return JsonResponse({'results': [], 'error': str(exc)}, status=503)
    def match(row):
        needle = re.sub(r'[^a-z0-9]', '', query.casefold())
        values = [row.get('station_code'), row.get('display_name'), row.get('city'),
                  *(row.get('aliases') or [])]
        return any(needle in re.sub(r'[^a-z0-9]', '', value.casefold())
                   for value in values if isinstance(value, str))
    results = []
    for row in data.get('results', []):
        code, name = row.get('station_code'), row.get('display_name')
        if not isinstance(code, str) or not re.fullmatch(r'[A-Z0-9]{2,5}', code) or not isinstance(name, str) or not match(row):
            continue
        results.append({'code': code, 'name': name[:100], 'city': str(row.get('city') or '')[:80],
                        'state': str(row.get('state') or '')[:80]})
    return JsonResponse({'results': results[:8]})


@login_required
@never_cache
def travel_search(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    flight_provider = active_flight_provider()
    mode = 'flight' if request.GET.get('mode') == 'flight' else 'rail'
    errors = {}
    today = timezone.now().astimezone(ZoneInfo(move.timezone)).date()
    default_date = max(move.move_date, today)
    initial = {'travel_date': default_date.isoformat(), 'passengers': 1, 'earliest': 0, 'latest': 23}
    initial.update({'cabin': '1', 'stops': '0'} if mode == 'flight' else {'train_class': 'any'})
    submitted = 'travel_date' in request.GET
    if not submitted:
        for field, address in (('origin', move.origin), ('destination', move.destination)):
            try:
                city = city_from_address(address)
                if mode == 'rail':
                    code, name, _ = station_details(city)
                    initial[field] = f'{name} ({code})'
                    initial[field + '_code'] = code
                else:
                    initial[field] = city
            except TravelSearchError as exc:
                errors[field] = str(exc)
                initial[field] = ''
                if mode == 'rail':
                    initial[field + '_code'] = ''
    form_class = FlightSearchForm if mode == 'flight' else RailSearchForm
    form = form_class(request.GET if submitted else initial, today=today)
    flights = trains = None
    if form.is_valid():
        data = form.cleaned_data
        earliest, latest = data['earliest'], data['latest']
        try:
            if mode == 'flight':
                flight_search = search_flights if flight_provider == 'serpapi' else search_kiwi_flights
                flights = flight_search(data['origin'], data['destination'], data['travel_date'], data['passengers'],
                                        data['cabin'] or '1', data['stops'] or '0', move.currency, earliest, latest)
                if flight_provider == 'serpapi':
                    first_with_token = next((row for row in flights['results'] if row.get('booking_token')), {})
                    request.session[f'flight_tokens_{move.pk}'] = {
                        'created': timezone.now().timestamp(),
                        'tokens': [row.get('booking_token', '') for row in flights['results']],
                        'details': [row.get('flight_numbers', '') for row in flights['results']],
                        'seller_params': {
                            'departure_id': first_with_token.get('from_code', ''),
                            'arrival_id': first_with_token.get('to_code', ''),
                            'outbound_date': data['travel_date'].isoformat(),
                            'type': '2', 'adults': data['passengers'],
                            'travel_class': data['cabin'] or '1', 'stops': data['stops'] or '0',
                            'currency': move.currency, 'gl': 'in', 'hl': 'en'},
                        'query': urlencode({'mode': 'flight', **{
                            key: value.isoformat() if hasattr(value, 'isoformat') else value
                            for key, value in data.items()}})}
                else:
                    request.session.pop(f'flight_tokens_{move.pk}', None)
            else:
                trains = search_trains(data['origin_code'], data['destination_code'], data['travel_date'],
                                       data['passengers'], data['train_class'] or 'any', earliest, latest)
        except TravelSearchError as exc:
            errors[mode] = str(exc)
    return render(request, 'moves/travel_search.html', {'move': move, 'form': form, 'flights': flights,
        'trains': trains, 'errors': errors, 'mode': mode,
        'flight_configured': flight_provider == 'kiwi' or bool(settings.SERPAPI_API_KEY),
        'rail_configured': bool(settings.RAILCORE_KEY)})


@login_required
@require_POST
@never_cache
def flight_options(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    saved = request.session.get(f'flight_tokens_{move.pk}', {})
    search_url = reverse('travel_search', args=[pk])
    if saved.get('query'):
        search_url += '?' + saved['query']
    try:
        index = int(request.POST.get('index', '-1'))
        if timezone.now().timestamp() - saved.get('created', 0) > 600:
            raise ValueError()
        token = saved['tokens'][index]
        if index < 0 or not token or len(token) > 5000:
            raise ValueError()
        seller_params = saved['seller_params']
        if (not isinstance(seller_params, dict)
                or not re.fullmatch(r'[A-Z]{3}', seller_params.get('departure_id', ''))
                or not re.fullmatch(r'[A-Z]{3}', seller_params.get('arrival_id', ''))
                or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', seller_params.get('outbound_date', ''))):
            raise ValueError()
    except (ValueError, TypeError, KeyError, IndexError):
        return render(request, 'moves/flight_options.html', {'move': move, 'search_url': search_url,
            'seller_error': 'Flight results expired. Return to the flight results and search again.'})
    try:
        data = cached('flight_options', [token, seller_params], lambda: serpapi({
            'engine': 'google_flights', **seller_params, 'booking_token': token}), 600)
    except TravelSearchError as exc:
        return render(request, 'moves/flight_options.html', {'move': move, 'search_url': search_url,
            'seller_error': f'Seller options are unavailable right now. {exc}'})
    choices = []
    for entry in data.get('booking_options', [])[:20]:
        seller = entry.get('together') or {}
        booking = seller.get('booking_request') or {}
        url = booking.get('url', '')
        if not isinstance(url, str):
            continue
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        post_data = booking.get('post_data', '')
        if (parsed.scheme != 'https' or parsed.hostname not in ('www.google.com', 'google.com')
                or not parsed.path.startswith('/travel/clk/') or not isinstance(post_data, str)
                or len(post_data) > 20000):
            continue
        fields = parse_qsl(post_data, keep_blank_values=True)
        if not fields or len(fields) > 20:
            continue
        seller_name = seller.get('book_with')
        choices.append({'seller': seller_name[:120] if isinstance(seller_name, str) else 'Seller', 'price': seller.get('price'),
                        'currency': move.currency, 'url': url, 'fields': fields,
                        'is_airline': seller.get('airline') is True})
    by_price = lambda choice: choice['price'] if isinstance(choice['price'], (int, float)) else float('inf')
    airline_choices = sorted((choice for choice in choices if choice['is_airline']), key=by_price)
    other_choices = sorted((choice for choice in choices if not choice['is_airline']), key=by_price)
    details = saved.get('details', [])
    flight_numbers = details[index] if isinstance(details, list) and index < len(details) else ''
    return render(request, 'moves/flight_options.html', {'move': move,
        'airline_choices': airline_choices, 'other_choices': other_choices,
        'flight_numbers': flight_numbers, 'search_url': search_url})


@login_required
def travel_list(request, pk):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    trips = move.travel_bookings.filter(is_archived=False)
    archived = move.travel_bookings.filter(is_archived=True)
    return render(request, 'moves/travel_list.html', {'move': move, 'trips': trips, 'archived': archived})


@login_required
def travel_edit(request, pk, trip_id=None):
    move = get_object_or_404(Move, pk=pk, owner=request.user)
    trip = get_object_or_404(TravelBooking, pk=trip_id, move=move, is_archived=False) if trip_id else TravelBooking(move=move)
    with timezone.override(ZoneInfo(move.timezone)):
        form = TravelBookingForm(request.POST if request.method == 'POST' else None, instance=trip, move=move,
                                 initial={'travel_date': move.move_date, 'passengers': 1} if not trip_id else None)
        if request.method == 'POST' and form.is_valid():
            form.save()
            appointment = reconcile_travel(trip)
            Move.objects.filter(pk=move.pk).update(replan_pending=True)
            if appointment and sync_one_if_connected(appointment) == 'failed':
                messages.warning(request, 'Ticket saved locally, but Google Calendar could not update. Use Sync now on your calendar page.')
            messages.success(request, 'Travel details saved. A ticket is confirmed only after you record its reference.')
            return redirect('travel_list', pk=pk)
        return render(request, 'moves/travel_form.html', {'move': move, 'trip': trip, 'form': form})


@login_required
@require_POST
def travel_archive(request, pk, trip_id):
    trip = get_object_or_404(TravelBooking, pk=trip_id, move_id=pk, move__owner=request.user)
    action = request.POST.get('action')
    if action not in ('archive', 'restore'):
        return HttpResponseBadRequest('Choose archive or restore.')
    trip.is_archived = action == 'archive'
    trip.save(update_fields=['is_archived'])
    appointment = reconcile_travel(trip)
    Move.objects.filter(pk=trip.move_id).update(replan_pending=True)
    if appointment and sync_one_if_connected(appointment) == 'failed':
        messages.warning(request, 'Ticket archive saved locally, but Google Calendar could not update. Use Sync now on your calendar page.')
    return redirect('travel_list', pk=pk)
