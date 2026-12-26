"""Read-only live fare searches. Keys stay on the Django server."""
import hashlib
import json
import re
from datetime import date, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from django.utils.dateparse import parse_datetime

from .places import PlacesError, request_json as places_request


class TravelSearchError(Exception):
    pass


def cached(kind, values, loader, seconds=600):
    fingerprint = hashlib.sha256(json.dumps(values, sort_keys=True, default=str).encode()).hexdigest()
    key = f'travel:{kind}:{fingerprint}'
    result = cache.get(key)
    if result is None:
        result = loader()
        cache.set(key, result, seconds)
    return result


def get_json(url, headers=None, railcore_response=False):
    try:
        with urlopen(Request(url, headers=headers or {'Accept': 'application/json'}), timeout=20) as response:
            raw = response.read(1000001)
        if len(raw) > 1000000:
            raise ValueError('Response too large')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError('Invalid response')
        return result
    except HTTPError as exc:
        if railcore_response:
            try:
                failure = json.loads(exc.read(3000))
            except (ValueError, UnicodeDecodeError):
                failure = {}
            if not isinstance(failure, dict):
                failure = {}
            error = failure.get('error') or {}
            if exc.code == 404 and isinstance(error, dict) and error.get('code') == 'NO_TRAINS_FOUND':
                return {'success': True, 'data': {'trains': []}}
            if exc.code == 403 and 'browser' in str(failure.get('detail', '')).lower():
                raise TravelSearchError('Rail search was blocked by the provider security filter. Try again later.') from exc
        if exc.code in (401, 403):
            raise TravelSearchError('The search provider rejected the app key. Check its setup.') from exc
        if exc.code in (402, 429):
            raise TravelSearchError('The search provider quota is exhausted. Try again later.') from exc
        raise TravelSearchError('The search provider is temporarily unavailable.') from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise TravelSearchError('The search provider could not return usable results. Try again later.') from exc


def city_from_address(address):
    def load():
        try:
            response = places_request('places:searchText', 'places.addressComponents',
                                      {'textQuery': address[:300], 'pageSize': 1})
        except PlacesError as exc:
            raise TravelSearchError('Could not identify a city from the move address. Enter a city below.') from exc
        places = response.get('places') or []
        parts = places[0].get('addressComponents', []) if places else []
        for kind in ('locality', 'postal_town', 'administrative_area_level_3', 'administrative_area_level_2'):
            for part in parts:
                if kind in part.get('types', []) and isinstance(part.get('longText'), str):
                    return part['longText'][:100]
        raise TravelSearchError('Could not identify a city from the move address. Enter a city below.')
    return cached('city', [address], load, 86400)


def serpapi(params):
    if not settings.SERPAPI_API_KEY:
        raise TravelSearchError('Flight search is not configured yet.')
    query = {'api_key': settings.SERPAPI_API_KEY, 'output': 'json', **params}
    result = get_json('https://serpapi.com/search.json?' + urlencode(query))
    if result.get('error'):
        raise TravelSearchError('Flight search could not return results for this route and date.')
    return result


def nearest_airport_name(city):
    try:
        response = places_request('places:searchText', 'places.displayName,places.primaryType',
                                  {'textQuery': 'airport near ' + city, 'pageSize': 5})
    except PlacesError as exc:
        raise TravelSearchError('Could not identify an airport. Enter its three-letter code in the city field.') from exc
    for place in response.get('places', []):
        name = place.get('displayName', {}).get('text', '')
        if place.get('primaryType') in ('airport', 'international_airport') and name:
            return name
    raise TravelSearchError('Could not identify an airport. Enter its three-letter code in the city field.')


def airport_code(city):
    city = city.strip()
    if re.fullmatch(r'[A-Za-z]{3}', city):
        return city.upper(), city.upper()

    def lookup(query):
        result = serpapi({'engine': 'google_flights_autocomplete', 'q': query,
                          'gl': 'in', 'hl': 'en', 'exclude_regions': 'true'})
        for suggestion in result.get('suggestions', []):
            for airport in suggestion.get('airports', []):
                code = airport.get('id', '')
                if re.fullmatch(r'[A-Z]{3}', code):
                    return code, airport.get('name', code)[:160]
        return None

    found = cached('airport', [city], lambda: lookup(city), 86400)
    if found:
        return found
    nearby = cached('nearby_airport', [city], lambda: nearest_airport_name(city), 86400)
    found = cached('airport', [nearby], lambda: lookup(nearby), 86400)
    if not found:
        raise TravelSearchError('No airport found for this city. Enter an airport code, such as PAT or IXE.')
    return found


def search_flights(origin, destination, travel_date, adults, cabin='1', stops='0', currency='INR', earliest=0, latest=23):
    from_code, from_name = airport_code(origin)
    to_code, to_name = airport_code(destination)
    if from_code == to_code:
        raise TravelSearchError('Choose different departure and arrival airports.')
    params = {'engine': 'google_flights', 'departure_id': from_code, 'arrival_id': to_code,
              'outbound_date': travel_date.isoformat(), 'type': '2', 'adults': adults,
              'travel_class': cabin, 'stops': stops, 'sort_by': '2', 'currency': currency,
              'gl': 'in', 'hl': 'en'}
    if earliest or latest != 23:
        params['outbound_times'] = f'{earliest},{latest}'
    result = cached('flights', params, lambda: serpapi(params), 600)
    options = []
    for item in (result.get('best_flights') or []) + (result.get('other_flights') or []):
        legs = item.get('flights') or []
        price = item.get('price')
        if not legs or not isinstance(price, (int, float)):
            continue
        first, last = legs[0], legs[-1]
        options.append({'price': price, 'currency': currency, 'airline': ', '.join(dict.fromkeys(
            str(leg.get('airline', '')) for leg in legs if leg.get('airline')))[:160],
            'departure': first.get('departure_airport', {}).get('time', ''),
            'arrival': last.get('arrival_airport', {}).get('time', ''),
            'duration': item.get('total_duration'), 'stops': max(0, len(legs)-1),
            'booking_token': item.get('booking_token', ''), 'from_code': from_code, 'to_code': to_code,
            'flight_numbers': ', '.join(str(leg['flight_number']) for leg in legs
                                        if isinstance(leg.get('flight_number'), str))[:160]})
    return {'from_name': from_name, 'to_name': to_name,
            'results': sorted(options, key=lambda row: row['price'])[:30]}


def railcore(path, params):
    if not settings.RAILCORE_KEY:
        raise TravelSearchError('Train search is not configured yet.')
    url = 'https://ir.railcore.tech/v1/' + path + '?' + urlencode(params)
    result = get_json(url, {'Accept': 'application/json', 'X-RailCore-Key': settings.RAILCORE_KEY,
                            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'},
                      railcore_response=True)
    if not result.get('success') or not isinstance(result.get('data'), dict):
        raise TravelSearchError('Train search could not return results for this route and date.')
    return result['data']


def station_details(city):
    city = city.strip()
    explicit_code = (city.upper() if re.fullmatch(r'[A-Za-z0-9]{2,5}', city)
                     and (city.isupper() or any(char.isdigit() for char in city)) else None)
    # RailCore uses the official railway spelling. Its fuzzy search for the common
    # spelling can otherwise rank Kanpur above Kanniyakumari.
    station_query = {'kanyakumari': 'Kanniyakumari'}.get(city.casefold(), city)
    try:
        data = cached('station', [station_query],
                      lambda: railcore('stations/search', {'q': station_query, 'limit': 5}), 86400)
    except TravelSearchError:
        if explicit_code:
            return explicit_code, explicit_code, None
        raise
    results = data.get('results') or []
    if explicit_code:
        results = [row for row in results if row.get('station_code') == explicit_code]
    else:
        def normalized(value):
            return re.sub(r'[^a-z0-9]', '', value.casefold()) if isinstance(value, str) else ''
        wanted = {normalized(city), normalized(station_query)}
        results = [row for row in results if any(normalized(value) in wanted for value in
                   (row.get('city'), row.get('display_name'), row.get('station_name'),
                    *(row.get('aliases') or [])))]
    if not results:
        if explicit_code:
            return explicit_code, explicit_code, None
        raise TravelSearchError('No matching railway station found for this place. Enter a station code or an official station name.')
    choice = results[0]
    code = choice.get('station_code', '')
    if not re.fullmatch(r'[A-Z0-9]{2,5}', code):
        raise TravelSearchError('Train search returned an invalid station. Enter a station code.')
    latitude, longitude = choice.get('latitude'), choice.get('longitude')
    coords = (latitude, longitude) if isinstance(latitude, (int, float)) and isinstance(longitude, (int, float)) else None
    return code, choice.get('display_name') or choice.get('station_name') or code, coords


def station_code(city):
    code, name, _ = station_details(city)
    return code, name


def search_trains(origin, destination, travel_date, passengers, train_class='any', earliest=0, latest=23):
    from_code, from_name, from_coords = station_details(origin)
    to_code, to_name, to_coords = station_details(destination)
    if from_code == to_code:
        raise TravelSearchError('Choose different departure and arrival stations.')
    params = {'from': from_code, 'to': to_code, 'date': travel_date.isoformat(), 'quota': 'GN'}
    route = cached('rail_route', params, lambda: railcore('routes/trains', {**params, 'match': 'city', 'trains': 'all'}), 600)
    fares = cached('rail_fares', params, lambda: railcore('fares/search', params), 600)
    by_number = {row.get('train_number'): row for row in route.get('trains', [])}
    class_names = {'SL': 'Sleeper', '3A': 'AC 3-tier', '3E': 'AC 3-tier economy',
                   '2A': 'AC 2-tier', '1A': 'AC first class', '2S': 'Second sitting',
                   'CC': 'AC chair car', 'EC': 'Executive chair car', 'FC': 'First class',
                   'EA': 'Executive Anubhuti', 'GS': 'General'}
    class_order = {code: index for index, code in enumerate(
        ('2S', 'SL', '3E', '3A', 'CC', '2A', 'EC', 'EA', '1A', 'FC', 'GS'))}
    options = []
    for row in fares.get('trains', []):
        number = row.get('train_number', '')
        detail = by_number.get(number)
        if not detail:
            continue
        if detail.get('to_station_code') != to_code:
            continue
        departure = detail.get('departure_time', '')
        if departure and re.fullmatch(r'\d{2}:\d{2}', departure) and not earliest <= int(departure[:2]) <= latest:
            continue
        fare_by_class = {fare.get('class_code'): fare.get('fare') for fare in row.get('fares', [])
                         if isinstance(fare, dict) and isinstance(fare.get('class_code'), str)
                         and isinstance(fare.get('fare'), (int, float)) and fare['fare'] >= 0}
        summary_by_class = {item.get('class_code'): item for item in detail.get('availability_summary', [])
                            if isinstance(item, dict) and isinstance(item.get('class_code'), str)}
        class_codes = set(fare_by_class) | {
            code for code in detail.get('classes', []) if isinstance(code, str)}
        if train_class != 'any' and train_class not in class_codes:
            continue
        classes = []
        for class_code in sorted(class_codes, key=lambda code: (class_order.get(code, 99), code)):
            summary = summary_by_class.get(class_code, {})
            updated = summary.get('last_updated_at')
            classes.append({'code': class_code, 'name': class_names.get(class_code, class_code),
                            'unit_price': fare_by_class.get(class_code),
                            'price': fare_by_class[class_code] * passengers if class_code in fare_by_class else None,
                            'availability': str(summary.get('text') or '')[:80],
                            'availability_updated': parse_datetime(updated) if isinstance(updated, str) else None})
        if not classes or all(item['availability'].strip().upper() == 'TRAIN CANCELLED' for item in classes):
            continue
        prices = [item['price'] for item in classes if item['price'] is not None
                  and not any(status in item['availability'].upper()
                              for status in ('REGRET', 'CANCELLED'))]
        options.append({'number': number, 'name': detail.get('train_name') or number,
                        'classes': classes, 'price': min(prices) if prices else None,
                        'currency': 'INR', 'departure': detail.get('departure_time', ''),
                        'arrival': detail.get('arrival_time', ''),
                        'duration': detail.get('duration_minutes'),
                        'from_code': detail.get('from_station_code') or from_code,
                        'to_code': detail.get('to_station_code') or to_code,
                        'travel_date': travel_date,
                        'booking_url': ('https://www.confirmtkt.com/train-seat-availability/' + number)
                        if isinstance(number, str) and re.fullmatch(r'\d{5}', number) else ''})
    try:
        connections = search_train_connections(from_code, to_code, from_coords, to_coords,
                                                travel_date, passengers, train_class, earliest, latest)
    except TravelSearchError:
        connections = []
    return {'from_name': from_name, 'to_name': to_name,
            'results': sorted(options, key=lambda row: (row['price'] is None, row['price'] or 0))[:50],
            'connections': connections}


# A small set of major interchange stations. Coordinates only select promising hubs;
# every displayed leg must come from RailCore for the requested travel date.
TRANSFER_HUBS = {
    'NDLS': (28.64, 77.22), 'LKO': (26.83, 80.92), 'HWH': (22.58, 88.34),
    'NGP': (21.15, 79.09), 'BPL': (23.27, 77.41), 'JHS': (25.45, 78.55),
    'BCT': (18.94, 72.83), 'PUNE': (18.53, 73.85), 'SC': (17.43, 78.50),
    'BZA': (16.52, 80.62), 'VSKP': (17.72, 83.30), 'MAS': (13.08, 80.27),
    'SBC': (12.98, 77.57), 'MAQ': (12.87, 74.84), 'ADI': (23.03, 72.59),
}


def distance_km(first, second):
    latitude1, longitude1 = map(radians, first)
    latitude2, longitude2 = map(radians, second)
    a = sin((latitude2-latitude1)/2)**2 + cos(latitude1)*cos(latitude2)*sin((longitude2-longitude1)/2)**2
    return 12742 * asin(min(1, sqrt(a)))


def connection_leg(row, journey_date, passengers, train_class):
    departure = row.get('departure_time')
    duration = row.get('duration_minutes')
    number = row.get('train_number')
    if (not isinstance(number, str) or not re.fullmatch(r'\d{5}', number)
            or not isinstance(departure, str) or not re.fullmatch(r'\d{2}:\d{2}', departure)
            or not isinstance(duration, int) or not 1 <= duration <= 4320):
        return None
    hour, minute = map(int, departure.split(':'))
    if hour > 23 or minute > 59:
        return None
    statuses = {item.get('class_code'): item for item in row.get('availability_summary', [])
                if isinstance(item, dict) and isinstance(item.get('class_code'), str)}
    codes = {code for code in row.get('classes', []) if isinstance(code, str)} | set(statuses)
    if train_class != 'any' and train_class not in codes:
        return None
    if codes and all(str(statuses.get(code, {}).get('text', '')).strip().upper() == 'TRAIN CANCELLED'
                     for code in codes):
        return None
    departure_at = datetime.combine(journey_date, datetime.min.time()).replace(hour=hour, minute=minute)
    classes = []
    for code in sorted(codes):
        item = statuses.get(code, {})
        fare = item.get('fare')
        updated = item.get('last_updated_at')
        classes.append({'code': code, 'fare': fare if isinstance(fare, (int, float)) and fare >= 0 else None,
                        'availability': str(item.get('text') or '')[:80],
                        'availability_updated': parse_datetime(updated) if isinstance(updated, str) else None})
    prices = [item['fare'] for item in classes if item['fare'] is not None
              and not any(status in item['availability'].upper()
                          for status in ('REGRET', 'CANCELLED'))]
    return {'number': number, 'name': row.get('train_name') or number,
            'from_code': row.get('from_station_code', ''), 'to_code': row.get('to_station_code', ''),
            'departure_at': departure_at, 'arrival_at': departure_at + timedelta(minutes=duration),
            'classes': classes, 'price': min(prices) * passengers if prices else None,
            'booking_url': 'https://www.confirmtkt.com/train-seat-availability/' + number}


def search_train_connections(from_code, to_code, from_coords, to_coords, travel_date,
                             passengers, train_class, earliest, latest):
    if not from_coords or not to_coords:
        return []
    hubs = sorted((hub for hub in TRANSFER_HUBS if hub not in (from_code, to_code)
                   and distance_km(from_coords, TRANSFER_HUBS[hub]) >= 100
                   and distance_km(TRANSFER_HUBS[hub], to_coords) >= 100),
                  key=lambda hub: distance_km(from_coords, TRANSFER_HUBS[hub])
                                  + distance_km(TRANSFER_HUBS[hub], to_coords))[:5]
    connections = []
    seen = set()
    for hub in hubs:
        first_params = {'from': from_code, 'to': hub, 'date': travel_date.isoformat(), 'quota': 'GN',
                        'match': 'city', 'trains': 'reserved'}
        try:
            first_route = cached('connection_route', first_params,
                                 lambda: railcore('routes/trains', first_params), 1800)
        except TravelSearchError:
            continue
        first_legs = [leg for row in first_route.get('trains', [])
                      if (leg := connection_leg(row, travel_date, passengers, train_class))
                      and earliest <= leg['departure_at'].hour <= latest]
        if not first_legs:
            continue
        candidate_dates = sorted({leg['arrival_at'].date() + timedelta(days=offset)
                                  for leg in first_legs for offset in (0, 1)})[:3]
        hub_connections = []
        for second_date in candidate_dates:
            second_params = {'from': hub, 'to': to_code, 'date': second_date.isoformat(),
                             'quota': 'GN', 'match': 'city', 'trains': 'reserved'}
            try:
                second_route = cached('connection_route', second_params,
                                      lambda params=second_params: railcore('routes/trains', params), 1800)
            except TravelSearchError:
                continue
            second_legs = [leg for row in second_route.get('trains', [])
                           if (leg := connection_leg(row, second_date, passengers, train_class))]
            for first in first_legs:
                for second in second_legs:
                    if first['number'] == second['number']:
                        continue
                    if second['to_code'] != to_code:
                        continue
                    if not first['to_code'] or not second['from_code']:
                        continue
                    station_change = first['to_code'] != second['from_code']
                    layover = int((second['departure_at'] - first['arrival_at']).total_seconds() // 60)
                    minimum_layover = 240 if station_change else 120
                    if not minimum_layover <= layover <= 1080:
                        continue
                    total_minutes = int((second['arrival_at'] - first['departure_at']).total_seconds() // 60)
                    if total_minutes > 5760:
                        continue
                    key = (first['number'], first['departure_at'], second['number'], second['departure_at'])
                    if key in seen:
                        continue
                    seen.add(key)
                    price = first['price'] + second['price'] if first['price'] is not None and second['price'] is not None else None
                    hub_connections.append({'first': first, 'second': second, 'hub': hub,
                                            'legs': [first, second],
                                            'station_change': station_change, 'layover_minutes': layover,
                                            'duration_minutes': total_minutes, 'price': price})
        hub_connections.sort(key=lambda item: (item['price'] is None, item['price'] or 0, item['duration_minutes']))
        connections.extend(hub_connections[:3])
    return sorted(connections, key=lambda item: (item['price'] is None, item['price'] or 0,
                                                 item['duration_minutes']))[:10]
