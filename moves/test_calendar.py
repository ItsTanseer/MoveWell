from datetime import timedelta
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .calendar_api import SCOPE, decrypt_token, encrypt_token, event_payload, sync_appointment
from .models import Appointment, CalendarConnection, Move, Provider, TravelBooking


@override_settings(GOOGLE_CALENDAR_CLIENT_ID='test-client', GOOGLE_CALENDAR_CLIENT_SECRET='test-secret',
                   GOOGLE_CALENDAR_REDIRECT_URI='http://127.0.0.1:8000/calendar/google/callback/',
                   CALENDAR_TOKEN_KEY='stable-test-token-key')
class CalendarTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('calendar-owner')
        self.other = User.objects.create_user('calendar-other')
        self.move = Move.objects.create(owner=self.owner, title='Move home',
            move_date=timezone.localdate() + timedelta(days=12), timezone='Asia/Kolkata',
            origin='Patna', destination='Udupi', home_size='2bed', budget=20000)
        self.provider = Provider.objects.create(move=self.move, name='Good Movers', service_type='mover')
        self.client.force_login(self.owner)

    def test_selected_then_confirmed_provider_creates_one_appointment_and_budget_record(self):
        url = reverse('provider_booking', args=[self.move.pk, self.provider.pk])
        local = (timezone.now() + timedelta(days=5)).astimezone(ZoneInfo(self.move.timezone))
        value = local.strftime('%Y-%m-%dT%H:%M')
        selected = {'booking_status': 'selected', 'booking_reference': '', 'booking_time': '',
                    'booking_end_time': '', 'agreed_price': ''}
        self.assertEqual(self.client.post(url, selected).status_code, 302)
        self.assertFalse(Appointment.objects.exists())
        confirmed = {**selected, 'booking_status': 'confirmed', 'booking_reference': 'MOV-123',
                     'booking_time': value, 'agreed_price': '4500'}
        self.assertEqual(self.client.post(url, confirmed).status_code, 302)
        appointment = Appointment.objects.get(provider=self.provider)
        self.assertTrue(appointment.confirmed)
        self.assertEqual(appointment.ends_at - appointment.starts_at, timedelta(hours=1))
        self.assertEqual(appointment.booking_reference, 'MOV-123')
        dashboard = self.client.get(reverse('move_detail', args=[self.move.pk]))
        self.assertContains(dashboard, 'Confirmed services and tickets')
        self.assertContains(dashboard, '4500.00')
        later = local + timedelta(hours=2)
        self.assertEqual(self.client.post(url, {**confirmed, 'booking_time': later.strftime('%Y-%m-%dT%H:%M')}).status_code, 302)
        self.assertEqual(Appointment.objects.count(), 1)
        appointment.refresh_from_db()
        self.assertEqual(appointment.starts_at.astimezone(ZoneInfo(self.move.timezone)).hour, later.hour)
        self.client.post(url, {**confirmed, 'booking_status': 'contacted'})
        appointment.refresh_from_db()
        self.assertFalse(appointment.confirmed)

    def test_confirmed_ticket_needs_actual_times_for_calendar_and_archive_cancels_it(self):
        url = reverse('travel_create', args=[self.move.pk])
        data = {'mode': 'rail', 'origin': 'Patna', 'destination': 'Udupi',
                'travel_date': self.move.move_date.isoformat(), 'passengers': '2',
                'status': 'confirmed', 'booking_reference': 'PNR-456',
                'booking_site': 'IRCTC', 'paid_amount': '2500'}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        trip = TravelBooking.objects.get()
        self.assertFalse(Appointment.objects.filter(travel_booking=trip).exists())
        self.assertEqual(self.client.post(reverse('travel_edit', args=[self.move.pk, trip.pk]), {
            **data, 'departure_time': '23:10',
            'arrival_date': (self.move.move_date + timedelta(days=1)).isoformat(),
            'arrival_time': '07:00'}).status_code, 302)
        appointment = Appointment.objects.get(travel_booking=trip)
        self.assertTrue(appointment.confirmed)
        self.assertFalse(appointment.all_day)
        self.assertEqual(appointment.starts_at.astimezone(ZoneInfo(self.move.timezone)).hour, 23)
        self.assertEqual(appointment.ends_at.astimezone(ZoneInfo(self.move.timezone)).date(),
                         self.move.move_date + timedelta(days=1))
        self.assertEqual(self.client.post(reverse('travel_edit', args=[self.move.pk, trip.pk]), {
            **data, 'departure_time': '23:10', 'arrival_time': ''}).status_code, 302)
        appointment.refresh_from_db()
        self.assertFalse(appointment.confirmed)
        self.assertEqual(self.client.post(reverse('travel_edit', args=[self.move.pk, trip.pk]), {
            **data, 'departure_time': '23:10',
            'arrival_date': (self.move.move_date + timedelta(days=1)).isoformat(),
            'arrival_time': '07:00'}).status_code, 302)
        self.assertEqual(self.client.post(reverse('travel_archive', args=[self.move.pk, trip.pk]),
                                          {'action': 'archive'}).status_code, 302)
        appointment.refresh_from_db()
        self.assertFalse(appointment.confirmed)

    def test_moving_day_is_created_on_move_save_and_updates_in_place(self):
        url = reverse('move_create')
        data = {'title': 'Next home', 'move_date': (timezone.localdate() + timedelta(days=20)).isoformat(),
                'timezone': 'Asia/Kolkata', 'origin': 'Old home', 'destination': 'New home',
                'home_size': '2bed', 'budget': '20000', 'currency': 'INR'}
        with patch('moves.views.sync_one_if_connected', return_value=None) as sync:
            self.assertEqual(self.client.post(url, data).status_code, 302)
        move = Move.objects.get(title='Next home')
        appointment = Appointment.objects.get(move=move, is_move_day=True)
        self.assertTrue(appointment.confirmed)
        self.assertTrue(appointment.all_day)
        self.assertEqual(appointment.starts_at.astimezone(ZoneInfo(move.timezone)).date(), move.move_date)
        payload = event_payload(appointment)
        self.assertEqual(payload['start'], {'date': move.move_date.isoformat()})
        self.assertEqual(payload['end'], {'date': (move.move_date + timedelta(days=1)).isoformat()})
        new_date = move.move_date + timedelta(days=2)
        with patch('moves.views.sync_one_if_connected', return_value=None) as update_sync:
            self.assertEqual(self.client.post(reverse('move_edit', args=[move.pk]), {
                **data, 'move_date': new_date.isoformat(), 'title': 'Next home updated'}).status_code, 302)
        appointment.refresh_from_db()
        self.assertEqual(Appointment.objects.filter(move=move, is_move_day=True).count(), 1)
        self.assertEqual(appointment.starts_at.astimezone(ZoneInfo(move.timezone)).date(), new_date)
        self.assertEqual(appointment.title, 'Moving day: Next home updated')
        sync.assert_called_once()
        update_sync.assert_called_once()
        self.assertEqual(self.client.get(reverse('appointment_edit', args=[move.pk, appointment.pk])).status_code, 404)

    def test_google_oauth_checks_state_and_encrypts_refresh_token(self):
        start = self.client.get(reverse('calendar_connect', args=[self.move.pk]))
        self.assertEqual(start.status_code, 302)
        query = parse_qs(urlsplit(start['Location']).query)
        self.assertEqual(query['scope'], [SCOPE])
        self.assertEqual(query['access_type'], ['offline'])
        self.assertNotEqual(query['state'][0], '')
        callback = reverse('calendar_callback')
        self.assertEqual(self.client.get(callback, {'state': 'wrong', 'code': 'code'}).status_code, 400)
        self.assertFalse(CalendarConnection.objects.exists())
        start = self.client.get(reverse('calendar_connect', args=[self.move.pk]))
        state = parse_qs(urlsplit(start['Location']).query)['state'][0]
        with patch('moves.calendar_views.token_exchange', return_value={
                'access_token': 'short-token', 'refresh_token': 'long-secret', 'scope': SCOPE}), \
             patch('moves.calendar_views.sync_move', return_value={
                 'saved': 0, 'removed': 0, 'unchanged': 0, 'failed': 0}) as sync:
            self.assertEqual(self.client.get(callback, {'state': state, 'code': 'code'}).status_code, 302)
        connection = CalendarConnection.objects.get(owner=self.owner)
        self.assertNotIn('long-secret', connection.encrypted_refresh_token)
        self.assertEqual(decrypt_token(connection.encrypted_refresh_token), 'long-secret')
        sync.assert_called_once()
        self.assertEqual(self.client.get(callback, {'state': state, 'code': 'code'}).status_code, 400)

    def test_event_id_survives_retry_updates_and_cancel(self):
        appointment = Appointment.objects.create(move=self.move, title='Pickup',
            starts_at=timezone.now() + timedelta(days=2), ends_at=timezone.now() + timedelta(days=2, hours=1),
            confirmed=True, booking_reference='ABC')
        api = Mock()
        api.request.return_value = (201, {})
        self.assertEqual(sync_appointment(appointment, api), 'saved')
        identifier = appointment.external_event_id
        self.assertTrue(identifier.startswith('mv'))
        self.assertEqual(api.request.call_args.args[0], 'POST')
        api.request.reset_mock()
        self.assertEqual(sync_appointment(appointment, api), 'unchanged')
        api.request.assert_not_called()
        appointment.title = 'Pickup changed'
        appointment.save(update_fields=['title'])
        api.request.return_value = (200, {})
        self.assertEqual(sync_appointment(appointment, api), 'saved')
        self.assertEqual(api.request.call_args.args[0], 'PUT')
        self.assertEqual(appointment.external_event_id, identifier)
        appointment.confirmed = False
        appointment.save(update_fields=['confirmed'])
        api.request.return_value = (204, {})
        self.assertEqual(sync_appointment(appointment, api), 'removed')
        self.assertEqual(api.request.call_args.args[0], 'DELETE')
        self.assertEqual(appointment.external_event_id, '')
        appointment.confirmed = True
        appointment.save(update_fields=['confirmed'])
        api.request.side_effect = [(409, {}), (200, {})]
        self.assertEqual(sync_appointment(appointment, api), 'saved')
        self.assertEqual(appointment.external_event_id, identifier)

    def test_calendar_pages_are_owner_scoped_and_sync_requires_post(self):
        self.assertContains(self.client.get(reverse('move_calendar', args=[self.move.pk])), 'Appointments and calendar')
        self.assertEqual(self.client.get(reverse('calendar_sync', args=[self.move.pk])).status_code, 405)
        self.client.force_login(self.other)
        for name in ('move_calendar', 'appointment_create', 'calendar_connect'):
            self.assertEqual(self.client.get(reverse(name, args=[self.move.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('calendar_sync', args=[self.move.pk])).status_code, 404)

    def test_manual_appointment_can_be_confirmed_and_canceled(self):
        start = (timezone.now() + timedelta(days=3)).astimezone(ZoneInfo(self.move.timezone)).replace(second=0, microsecond=0)
        data = {'title': 'Key handover', 'starts_at': start.strftime('%Y-%m-%dT%H:%M'),
                'ends_at': (start + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),
                'booking_reference': 'KEY-1', 'confirmed': 'on'}
        self.assertEqual(self.client.post(reverse('appointment_create', args=[self.move.pk]), data).status_code, 302)
        appointment = Appointment.objects.get(title='Key handover')
        self.assertTrue(appointment.confirmed)
        self.assertEqual(appointment.starts_at.astimezone(ZoneInfo(self.move.timezone)).hour, start.hour)
        data.pop('confirmed')
        self.assertEqual(self.client.post(reverse('appointment_edit', args=[self.move.pk, appointment.pk]), data).status_code, 302)
        appointment.refresh_from_db()
        self.assertFalse(appointment.confirmed)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('appointment_edit', args=[self.move.pk, appointment.pk])).status_code, 404)

    def test_connection_reports_partial_sync_failure(self):
        start = self.client.get(reverse('calendar_connect', args=[self.move.pk]))
        state = parse_qs(urlsplit(start['Location']).query)['state'][0]
        with patch('moves.calendar_views.token_exchange', return_value={
                'access_token': 'short-token', 'refresh_token': 'long-secret', 'scope': SCOPE}), \
             patch('moves.calendar_views.sync_move', return_value={
                 'saved': 0, 'removed': 0, 'unchanged': 0, 'failed': 1}):
            response = self.client.get(reverse('calendar_callback'), {'state': state, 'code': 'code'}, follow=True)
        self.assertContains(response, '1 event(s) could not sync')
        self.assertTrue(CalendarConnection.objects.filter(owner=self.owner).exists())

    @patch('moves.provider_views.sync_one_if_connected', return_value='failed')
    def test_google_failure_does_not_lose_confirmed_provider_booking(self, sync):
        url = reverse('provider_booking', args=[self.move.pk, self.provider.pk])
        start = (timezone.now() + timedelta(days=4)).astimezone(ZoneInfo(self.move.timezone))
        response = self.client.post(url, {'booking_status': 'confirmed',
            'booking_reference': 'MOV-321', 'booking_time': start.strftime('%Y-%m-%dT%H:%M'), 'booking_end_time': '',
            'agreed_price': '5000'})
        self.assertEqual(response.status_code, 302)
        self.provider.refresh_from_db()
        self.assertEqual(self.provider.booking_status, 'confirmed')
        self.assertEqual(self.provider.booking_reference, 'MOV-321')
        self.assertTrue(Appointment.objects.get(provider=self.provider).confirmed)
        sync.assert_called_once()
