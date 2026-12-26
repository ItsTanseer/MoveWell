from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .kiwi_search import safe_booking_url, search_kiwi_flights
from .travel import active_flight_provider
from .travel_search import nearest_airport_name
from .models import Move


@override_settings(FLIGHT_SEARCH_PROVIDER='kiwi', SERPAPI_API_KEY='', RAILCORE_KEY='')
class KiwiSearchTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user('kiwi-owner')
        self.move = Move.objects.create(owner=self.owner, title='Kiwi trip',
            move_date=timezone.localdate()+timedelta(days=20), origin='Patna street',
            destination='Udupi street', home_size='2bed', budget=20000)
        self.client.force_login(self.owner)

    @patch('moves.travel.search_trains')
    @patch('moves.travel.search_kiwi_flights')
    @patch('moves.travel.city_from_address')
    def test_first_open_uses_kiwi_without_serpapi_key(self, city, kiwi, trains):
        city.side_effect = ['Patna', 'Udupi']
        kiwi.return_value = {'from_name': 'Patna', 'to_name': 'Mangaluru International Airport',
            'source': 'kiwi', 'results': [{'price': 4000, 'currency': 'INR', 'airline': 'IndiGo',
                'from_code': 'PAT', 'to_code': 'IXE', 'departure': '2027-01-20T12:50:00',
                'arrival': '2027-01-20T20:25:00', 'stops': 1, 'duration': 455,
                'book_url': 'https://kiwi.com/u/example'}]}
        trains.return_value = {'from_name': 'Patna', 'to_name': 'Udupi', 'results': []}
        response = self.client.get(reverse('travel_search', args=[self.move.pk]), {'mode': 'flight'})
        self.assertContains(response, 'Book on Kiwi.com')
        self.assertContains(response, 'https://kiwi.com/u/example')
        kiwi.assert_called_once()
        trains.assert_not_called()
        self.assertNotIn(f'flight_tokens_{self.move.pk}', self.client.session)

    @patch('moves.kiwi_search.nearest_airport_name')
    @patch('moves.kiwi_search.call_search')
    def test_no_city_results_retries_nearby_airports_and_sorts(self, call, nearby):
        nearby.side_effect = ['Patna Airport', 'Mangaluru International Airport']
        call.side_effect = [
            {'currency': 'INR', 'itineraries': []},
            {'currency': 'INR', 'itineraries': [
                {'price': 7000, 'bookingUrl': 'https://kiwi.com/u/expensive',
                 'outbound': {'route': ['PAT', 'IXE'], 'stops': 0, 'segments': []}},
                {'price': 5000, 'bookingUrl': 'https://kiwi.com/u/cheap',
                 'outbound': {'route': ['PAT', 'IXE'], 'stops': 0, 'segments': []}}]},
        ]
        result = search_kiwi_flights('Patna', 'Udupi', self.move.move_date, 1)
        self.assertEqual([row['price'] for row in result['results']], [5000, 7000])
        self.assertEqual(result['to_name'], 'Mangaluru International Airport')
        self.assertEqual(call.call_args.args[0]['flyTo'], 'Mangaluru International Airport')

    def test_booking_url_requires_kiwi_https(self):
        self.assertEqual(safe_booking_url('https://kiwi.com/u/flight'), 'https://kiwi.com/u/flight')
        self.assertEqual(safe_booking_url('https://kiwi.com.evil.test/u/flight'), '')
        self.assertEqual(safe_booking_url('javascript:alert(1)'), '')

    @override_settings(FLIGHT_SEARCH_PROVIDER='auto')
    def test_auto_uses_kiwi_without_key(self):
        self.assertEqual(active_flight_provider(), 'kiwi')

    @override_settings(FLIGHT_SEARCH_PROVIDER='auto', SERPAPI_API_KEY='configured')
    def test_auto_uses_serpapi_when_key_is_added(self):
        self.assertEqual(active_flight_provider(), 'serpapi')

    @patch('moves.travel_search.places_request')
    def test_nearby_airport_accepts_international_airport(self, places):
        places.return_value = {'places': [
            {'displayName': {'text': 'Unrelated'}, 'primaryType': 'bus_stop'},
            {'displayName': {'text': 'Mangaluru International Airport'},
             'primaryType': 'international_airport'},
            {'displayName': {'text': 'Hubballi Airport'}, 'primaryType': 'airport'}]}
        self.assertEqual(nearest_airport_name('Udupi'), 'Mangaluru International Airport')
