from datetime import datetime, timedelta
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Move
from .travel_search import TravelSearchError, get_json, search_flights, search_trains, search_train_connections, station_details


@override_settings(SERPAPI_API_KEY='test', RAILCORE_KEY='test', GOOGLE_PLACES_API_KEY='test',
                   FLIGHT_SEARCH_PROVIDER='serpapi')
class TravelSearchTests(TestCase):
    seller_params = {'departure_id': 'PAT', 'arrival_id': 'IXE',
                     'outbound_date': '2027-01-10', 'type': '2', 'adults': 1,
                     'travel_class': '1', 'stops': '0', 'currency': 'INR',
                     'gl': 'in', 'hl': 'en'}

    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user('search-owner')
        self.other = User.objects.create_user('search-other')
        self.move = Move.objects.create(owner=self.owner, title='Journey',
            move_date=timezone.localdate()+timedelta(days=14), origin='Old street, Patna',
            destination='New street, Udupi', home_size='2bed', budget=20000)
        self.client.force_login(self.owner)

    @patch('moves.travel.search_trains')
    @patch('moves.travel.search_flights')
    @patch('moves.travel.station_details')
    @patch('moves.travel.city_from_address')
    def test_first_visit_searches_trains_only_and_owner_scoped(self, city, stations, flights, trains):
        city.side_effect = ['Patna', 'Udupi']
        stations.side_effect = [('PNBE', 'Patna Junction', None), ('UD', 'Udupi', None)]
        trains.return_value = {'from_name': 'Patna Jn', 'to_name': 'Udupi',
            'results': [{'price': 900, 'currency': 'INR', 'name': 'Train',
                         'number': '12345', 'classes': [
                             {'code': 'SL', 'name': 'Sleeper', 'unit_price': 900, 'price': 900,
                              'availability': 'WL 5', 'availability_updated': timezone.now()},
                             {'code': '3A', 'name': 'AC 3-tier', 'unit_price': 2300, 'price': 2300,
                              'availability': '', 'availability_updated': None}],
                         'departure': '09:00', 'arrival': '21:00',
                         'from_code': 'PNBE', 'to_code': 'UD', 'travel_date': self.move.move_date,
                         'booking_url': 'https://www.confirmtkt.com/train-seat-availability/12345'}]}
        page = self.client.get(reverse('travel_search', args=[self.move.pk]))
        self.assertContains(page, 'Patna Junction (PNBE)')
        self.assertContains(page, 'INR 900')
        self.assertContains(page, '3A · AC 3-tier')
        self.assertContains(page, 'INR 2300 per traveler')
        self.assertContains(page, 'WL 5')
        self.assertContains(page, 'Seat status unavailable here')
        self.assertContains(page, 'PNBE → UD')
        self.assertContains(page, 'View train 12345 on ConfirmTkt')
        self.assertContains(page, 'https://www.confirmtkt.com/train-seat-availability/12345')
        self.assertNotContains(page, 'Copy details')
        self.assertNotContains(page, 'Open IRCTC search')
        self.assertNotContains(page, 'Check train 12345 on IRCTC')
        self.assertNotContains(page, 'See sellers for this flight')
        self.assertNotContains(page, 'Cabin:')
        flights.assert_not_called(); trains.assert_called_once()
        self.assertEqual(trains.call_args.args[:2], ('PNBE', 'UD'))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('travel_search', args=[self.move.pk])).status_code, 404)

    @patch('moves.travel.search_trains')
    @patch('moves.travel.station_details')
    @patch('moves.travel.city_from_address')
    def test_past_move_date_defaults_to_today(self, city, stations, trains):
        self.move.move_date = timezone.localdate() - timedelta(days=1)
        self.move.save(update_fields=['move_date'])
        city.side_effect = ['Patna', 'Udupi']
        stations.side_effect = [('PNBE', 'Patna Junction', None), ('UD', 'Udupi', None)]
        trains.return_value = {'from_name': 'Patna', 'to_name': 'Udupi', 'results': []}
        page = self.client.get(reverse('travel_search', args=[self.move.pk]))
        self.assertContains(page, f'value="{timezone.localdate().isoformat()}"')
        self.assertEqual(trains.call_args.args[2], timezone.localdate())

    @patch('moves.travel.search_trains')
    @patch('moves.travel.search_flights')
    @patch('moves.travel.city_from_address')
    def test_flight_mode_uses_flight_form_only(self, city, flights, trains):
        city.side_effect = ['Patna', 'Udupi']
        flights.return_value = {'from_name': 'Patna Airport', 'to_name': 'Mangaluru Airport',
            'results': [{'price': 2500, 'currency': 'INR', 'airline': 'Airline', 'from_code': 'PAT',
                         'to_code': 'IXE', 'departure': '10:00', 'arrival': '14:00',
                         'stops': 1, 'duration': 240, 'booking_token': 'token'}]}
        page = self.client.get(reverse('travel_search', args=[self.move.pk]), {'mode': 'flight'})
        self.assertContains(page, 'Patna Airport')
        self.assertContains(page, 'See sellers for this flight')
        self.assertContains(page, 'Cabin')
        self.assertNotContains(page, 'Show trains with this class')
        flights.assert_called_once(); trains.assert_not_called()
        self.assertEqual(self.client.session[f'flight_tokens_{self.move.pk}']['tokens'], ['token'])
        self.assertEqual(self.client.session[f'flight_tokens_{self.move.pk}']['seller_params']['departure_id'], 'PAT')

    @patch('moves.travel.search_trains')
    def test_train_search_requires_selected_station_codes(self, trains):
        page = self.client.get(reverse('travel_search', args=[self.move.pk]), {
            'mode': 'rail', 'origin': 'Patna', 'destination': 'Kanyakumari',
            'travel_date': self.move.move_date.isoformat(), 'passengers': 1,
            'train_class': 'any', 'earliest': 0, 'latest': 23})
        self.assertContains(page, 'Choose a station from the suggestions.')
        trains.assert_not_called()
        stale = self.client.get(reverse('travel_search', args=[self.move.pk]), {
            'mode': 'rail', 'origin': 'Kanyakumari (CAPE)', 'origin_code': 'CNB',
            'destination': 'Udupi (UD)', 'destination_code': 'UD',
            'travel_date': self.move.move_date.isoformat(), 'passengers': 1,
            'train_class': 'any', 'earliest': 0, 'latest': 23})
        self.assertContains(stale, 'Choose the station again after changing its name.')
        trains.assert_not_called()

    @patch('moves.travel.railcore')
    def test_station_suggestions_filter_wrong_city_and_respect_owner(self, api):
        api.return_value = {'results': [
            {'station_code': 'CNB', 'display_name': 'Kanpur Central', 'city': 'Kanpur'},
            {'station_code': 'CAPE', 'display_name': 'Kanniyakumari',
             'city': 'Kanyakumari', 'state': 'Tamil Nadu'}]}
        url = reverse('travel_station_suggestions', args=[self.move.pk])
        self.assertEqual(self.client.get(url, {'q': 'ka'}).json()['results'], [])
        results = self.client.get(url, {'q': 'kanyakumari'}).json()['results']
        self.assertEqual([row['code'] for row in results], ['CAPE'])
        self.assertEqual(api.call_args.args[1]['q'], 'kanniyakumari')
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url, {'q': 'patna'}).status_code, 404)

    @patch('moves.travel.serpapi', side_effect=TravelSearchError('The search provider is temporarily unavailable.'))
    @patch('moves.travel.search_flights')
    def test_seller_error_keeps_search_date_without_searching_again(self, flights, sellers):
        travel_date = self.move.move_date + timedelta(days=4)
        flights.return_value = {'from_name': 'Patna', 'to_name': 'Udupi', 'results': [
            {'price': 2000, 'currency': 'INR', 'airline': 'Airline', 'from_code': 'PAT',
             'to_code': 'IXE', 'departure': '10:00', 'arrival': '12:00', 'stops': 0,
             'booking_token': 'selected-token'}]}
        url = reverse('travel_search', args=[self.move.pk])
        page = self.client.get(url, {'mode': 'flight', 'origin': 'Patna', 'destination': 'Udupi',
            'travel_date': travel_date.isoformat(), 'passengers': 1, 'cabin': '1', 'stops': '0',
            'train_class': 'any', 'earliest': 0, 'latest': 23})
        self.assertContains(page, 'See sellers for this flight')
        self.assertIn('travel_date=' + travel_date.isoformat(), self.client.session[
            f'flight_tokens_{self.move.pk}']['query'])
        seller_page = self.client.post(reverse('travel_flight_options', args=[self.move.pk]), {'index': '0'})
        self.assertEqual(seller_page.status_code, 200)
        self.assertContains(seller_page, 'Seller options are unavailable right now')
        self.assertContains(seller_page, 'travel_date=' + travel_date.isoformat())
        self.assertContains(seller_page, 'mode=flight')
        self.assertNotContains(seller_page, 'Trains:')
        flights.assert_called_once()
        sellers.assert_called_once()
        self.assertEqual(sellers.call_args.args[0]['departure_id'], 'PAT')
        self.assertEqual(sellers.call_args.args[0]['arrival_id'], 'IXE')
        self.assertEqual(sellers.call_args.args[0]['outbound_date'], travel_date.isoformat())

    @patch('moves.travel_search.serpapi')
    def test_flights_resolve_airports_and_sort_prices(self, api):
        def response(params):
            if params['engine'] == 'google_flights_autocomplete':
                code = 'PAT' if params['q'] == 'Patna' else 'IXE'
                return {'suggestions': [{'airports': [{'id': code, 'name': params['q']+' Airport'}]}]}
            return {'best_flights': [{'price': 5000, 'flights': [{'airline': 'B',
                'departure_airport': {'time': '09:00'}, 'arrival_airport': {'time': '12:00'}}]}],
                'other_flights': [{'price': 3000, 'flights': [{'airline': 'A',
                'departure_airport': {'time': '10:00'}, 'arrival_airport': {'time': '13:00'}}]}]}
        api.side_effect = response
        result = search_flights('Patna', 'Mangaluru', self.move.move_date, 1)
        self.assertEqual([row['price'] for row in result['results']], [3000, 5000])
        self.assertEqual(result['results'][0]['from_code'], 'PAT')

    @patch('moves.travel_search.railcore')
    def test_trains_join_route_and_fares_then_sort(self, api):
        def response(path, params):
            if path == 'stations/search':
                code = 'PNBE' if params['q'] == 'Patna' else 'UD'
                return {'results': [{'station_code': code, 'display_name': params['q']} ]}
            if path == 'routes/trains':
                return {'trains': [{'train_number': '99998', 'train_name': 'Wrong destination',
                                    'departure_time': '08:00', 'to_station_code': 'CNB'},
                                   {'train_number': '1', 'train_name': 'One', 'departure_time': '09:00',
                                    'to_station_code': 'UD'},
                                   {'train_number': '13037', 'train_name': 'Kumbha Express', 'departure_time': '12:00',
                                    'to_station_code': 'UD',
                                    'classes': ['SL', '3A', '2A'],
                                    'availability_summary': [{'class_code': '3A', 'text': 'AVAILABLE-4',
                                        'last_updated_at': '2026-12-22T08:15:46+05:30'}]}]}
            return {'trains': [{'train_number': '99999', 'fares': [{'class_code': 'SL', 'fare': 1}]},
                               {'train_number': '99998', 'fares': [{'class_code': 'SL', 'fare': 1}]},
                               {'train_number': '1', 'fares': [{'class_code': 'SL', 'fare': 800}]},
                               {'train_number': '13037', 'fares': [
                                   {'class_code': 'SL', 'fare': 500}, {'class_code': '3A', 'fare': 1100}]}]}
        api.side_effect = response
        result = search_trains('Patna', 'Udupi', self.move.move_date, 2)
        self.assertEqual([row['price'] for row in result['results']], [1000, 1600])
        self.assertEqual(result['results'][0]['number'], '13037')
        self.assertEqual([item['code'] for item in result['results'][0]['classes']], ['SL', '3A', '2A'])
        self.assertEqual(result['results'][0]['classes'][1]['price'], 2200)
        self.assertEqual(result['results'][0]['classes'][1]['availability'], 'AVAILABLE-4')
        self.assertIsNone(result['results'][0]['classes'][2]['unit_price'])
        self.assertEqual(result['results'][0]['from_code'], 'PNBE')
        self.assertEqual(result['results'][0]['to_code'], 'UD')
        self.assertEqual(result['results'][0]['travel_date'], self.move.move_date)
        self.assertEqual(result['results'][0]['booking_url'],
                         'https://www.confirmtkt.com/train-seat-availability/13037')
        filtered = search_trains('Patna', 'Udupi', self.move.move_date, 2, train_class='3A')
        self.assertEqual(len(filtered['results']), 1)
        self.assertEqual(len(filtered['results'][0]['classes']), 3)

    @patch('moves.travel_search.railcore')
    def test_station_lookup_rejects_fuzzy_wrong_city_and_resolves_kanyakumari(self, api):
        def response(path, params):
            if params['q'] == 'Kanniyakumari':
                return {'results': [{'station_code': 'CNB', 'city': 'Kanpur',
                                      'display_name': 'Kanpur Central Junction'},
                                     {'station_code': 'CAPE', 'city': 'Kanyakumari',
                                      'display_name': 'Kanniyakumari',
                                      'latitude': 8.09, 'longitude': 77.54}]}
            return {'results': [{'station_code': 'CNB', 'city': 'Kanpur',
                                 'display_name': 'Kanpur Central Junction'}]}
        api.side_effect = response
        self.assertEqual(station_details('kanyakumari')[0], 'CAPE')
        with self.assertRaisesRegex(TravelSearchError, 'No matching railway station'):
            station_details('Unknownville')

    @patch('moves.travel_search.TRANSFER_HUBS', {'NGP': (21.15, 79.09)})
    @patch('moves.travel_search.railcore')
    def test_one_change_requires_real_legs_and_safe_transfer(self, api):
        def response(path, params):
            if params['to'] == 'NGP':
                return {'trains': [{'train_number': '12345', 'train_name': 'First train',
                    'from_station_code': 'PNBE', 'to_station_code': 'NGP',
                    'departure_time': '08:00', 'duration_minutes': 600, 'classes': ['SL'],
                    'availability_summary': [{'class_code': 'SL', 'fare': 400,
                                               'text': 'AVAILABLE-8'}]}]}
            return {'trains': [
                {'train_number': '23456', 'train_name': 'Too soon',
                 'from_station_code': 'NGP', 'to_station_code': 'UD',
                 'departure_time': '19:00', 'duration_minutes': 360, 'classes': ['SL']},
                {'train_number': '45678', 'train_name': 'Wrong destination',
                 'from_station_code': 'NGP', 'to_station_code': 'NCJ',
                 'departure_time': '21:00', 'duration_minutes': 360, 'classes': ['SL']},
                {'train_number': '34567', 'train_name': 'Second train',
                 'from_station_code': 'NGP', 'to_station_code': 'UD',
                 'departure_time': '21:00', 'duration_minutes': 360, 'classes': ['SL'],
                 'availability_summary': [{'class_code': 'SL', 'fare': 600,
                                            'text': 'WL 3'}]}]}
        api.side_effect = response
        results = search_train_connections('PNBE', 'UD', (25.60, 85.13), (13.34, 74.75),
                                           self.move.move_date, 2, 'any', 0, 23)
        self.assertEqual(len(results), 1)
        journey = results[0]
        self.assertEqual([leg['number'] for leg in journey['legs']], ['12345', '34567'])
        self.assertEqual(journey['layover_minutes'], 180)
        self.assertEqual(journey['price'], 2000)
        self.assertEqual(journey['second']['arrival_at'].date(), self.move.move_date + timedelta(days=1))
        self.assertEqual(journey['first']['booking_url'],
                         'https://www.confirmtkt.com/train-seat-availability/12345')

    @patch('moves.travel.search_trains')
    @patch('moves.travel.city_from_address')
    def test_one_change_renders_both_trains_and_booking_links(self, city, trains):
        city.side_effect = ['Patna', 'Udupi']
        departure = datetime.combine(self.move.move_date, datetime.min.time()).replace(hour=8)
        first = {'number': '12345', 'name': 'First train', 'from_code': 'PNBE', 'to_code': 'NGP',
                 'departure_at': departure, 'arrival_at': departure + timedelta(hours=10),
                 'classes': [{'code': 'SL', 'fare': 400, 'availability': 'AVAILABLE-8',
                              'availability_updated': None}],
                 'booking_url': 'https://www.confirmtkt.com/train-seat-availability/12345'}
        second = {'number': '34567', 'name': 'Second train', 'from_code': 'NGP', 'to_code': 'UD',
                  'departure_at': departure + timedelta(hours=13),
                  'arrival_at': departure + timedelta(hours=19), 'classes': [],
                  'booking_url': 'https://www.confirmtkt.com/train-seat-availability/34567'}
        trains.return_value = {'from_name': 'Patna', 'to_name': 'Udupi', 'results': [],
            'connections': [{'first': first, 'second': second, 'legs': [first, second],
                             'hub': 'NGP', 'price': 1000, 'duration_minutes': 1140,
                             'layover_minutes': 180, 'station_change': False}]}
        page = self.client.get(reverse('travel_search', args=[self.move.pk]), {'mode': 'rail',
            'origin': 'Patna Junction (PNBE)', 'origin_code': 'PNBE',
            'destination': 'Udupi (UD)', 'destination_code': 'UD',
            'travel_date': self.move.move_date.isoformat(),
            'passengers': 1, 'train_class': 'any', 'earliest': 0, 'latest': 23})
        self.assertContains(page, 'Change at NGP')
        self.assertContains(page, 'First train (12345)')
        self.assertContains(page, 'Second train (34567)')
        self.assertContains(page, 'train-seat-availability/12345')
        self.assertContains(page, 'train-seat-availability/34567')

    @patch('moves.travel.serpapi')
    def test_flight_seller_handoff_is_whitelisted(self, api):
        session = self.client.session
        session[f'flight_tokens_{self.move.pk}'] = {'created': timezone.now().timestamp(), 'tokens': ['valid-token'],
                                                    'seller_params': self.seller_params}
        session.save()
        api.return_value = {'booking_options': [{'together': {'book_with': 'Airline', 'price': 3500,
            'booking_request': {'url': 'https://www.google.com/travel/clk/f', 'post_data': 'u=safe'}}},
            {'together': {'book_with': 'Bad', 'booking_request': {
                'url': 'https://evil.example/collect', 'post_data': 'u=bad'}}}]}
        page = self.client.post(reverse('travel_flight_options', args=[self.move.pk]), {'index': '0'})
        self.assertContains(page, 'Airline')
        self.assertContains(page, 'https://www.google.com/travel/clk/f')
        self.assertNotContains(page, 'evil.example')

    @patch('moves.travel.serpapi')
    def test_airline_handoff_appears_before_cheaper_reseller(self, api):
        session = self.client.session
        session[f'flight_tokens_{self.move.pk}'] = {
            'created': timezone.now().timestamp(), 'tokens': ['selected-token'],
            'details': ['6E 432, 6E 7551'], 'seller_params': self.seller_params}
        session.save()
        def offer(name, price, airline):
            return {'together': {'book_with': name, 'price': price, 'airline': airline,
                'booking_request': {'url': 'https://www.google.com/travel/clk/f',
                                    'post_data': 'u=' + name}}}
        api.return_value = {'booking_options': [offer('Reseller', 2000, False),
                                                 offer('IndiGo', 2500, True)]}
        page = self.client.post(reverse('travel_flight_options', args=[self.move.pk]), {'index': '0'})
        html = page.content.decode()
        self.assertLess(html.index('Book with the airline'), html.index('Other booking sites'))
        self.assertLess(html.index('Continue to IndiGo'), html.index('Continue to Reseller'))
        self.assertContains(page, 'Continue to IndiGo')

    @patch('moves.travel.serpapi')
    def test_missing_airline_handoff_shows_flight_number(self, api):
        session = self.client.session
        session[f'flight_tokens_{self.move.pk}'] = {
            'created': timezone.now().timestamp(), 'tokens': ['selected-token'],
            'details': ['6E 432'], 'seller_params': self.seller_params}
        session.save()
        api.return_value = {'booking_options': []}
        page = self.client.post(reverse('travel_flight_options', args=[self.move.pk]), {'index': '0'})
        self.assertContains(page, 'No airline website handoff')
        self.assertContains(page, '6E 432')

    @patch('moves.travel_search.urlopen')
    def test_railcore_no_trains_is_empty_result_not_key_error(self, open_url):
        open_url.side_effect = HTTPError('https://ir.railcore.tech/v1/routes/trains', 404,
            'Not found', {}, BytesIO(b'{"error":{"code":"NO_TRAINS_FOUND"}}'))
        self.assertEqual(get_json('https://ir.railcore.tech/v1/routes/trains', railcore_response=True),
                         {'success': True, 'data': {'trains': []}})

    @patch('moves.travel_search.urlopen')
    def test_railcore_security_block_is_not_reported_as_bad_key(self, open_url):
        open_url.side_effect = HTTPError('https://ir.railcore.tech/v1/stations/search', 403,
            'Forbidden', {}, BytesIO(b'{"detail":"The site owner has blocked access based on your browser signature."}'))
        with self.assertRaisesRegex(TravelSearchError, 'security filter'):
            get_json('https://ir.railcore.tech/v1/stations/search', railcore_response=True)
