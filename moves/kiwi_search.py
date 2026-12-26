"""Kiwi's public, read-only MCP flight search. Checkout remains on Kiwi.com."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .travel_search import TravelSearchError, cached, nearest_airport_name


MCP_URL = 'https://mcp.kiwi.com'
MCP_VERSION = '2025-03-26'
CABINS = {'1': 'M', '2': 'W', '3': 'C', '4': 'F'}


def call_search(arguments):
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                       'params': {'name': 'search-flight', 'arguments': arguments}}).encode()
    request = Request(MCP_URL, data=body, headers={
        'Content-Type': 'application/json',
        'Accept': 'application/json, text/event-stream',
        'MCP-Protocol-Version': MCP_VERSION,
    })
    try:
        with urlopen(request, timeout=40) as response:
            raw = response.read(2000001)
            content_type = response.headers.get('Content-Type', '')
    except HTTPError as exc:
        if exc.code == 429:
            raise TravelSearchError('Kiwi flight search is busy. Try again later.') from exc
        raise TravelSearchError('Kiwi flight search is unavailable right now.') from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise TravelSearchError('Could not reach Kiwi flight search. Try again later.') from exc
    if len(raw) > 2000000:
        raise TravelSearchError('Kiwi returned too much data for this search.')
    try:
        if 'text/event-stream' in content_type:
            events = [json.loads(line[6:]) for line in raw.decode('utf-8').splitlines()
                      if line.startswith('data: ') and line[6:] != '[DONE]']
            envelope = next(item for item in events if item.get('id') == 1)
        else:
            envelope = json.loads(raw)
        result = envelope['result']
        structured = result['structuredContent']
        if result.get('isError') or structured.get('error') or not isinstance(structured.get('itineraries'), list):
            raise ValueError('Search failed')
        return structured
    except (ValueError, KeyError, TypeError, StopIteration, UnicodeDecodeError) as exc:
        raise TravelSearchError('Kiwi returned an unreadable flight search response.') from exc


def safe_booking_url(value):
    if not isinstance(value, str) or len(value) > 2000:
        return ''
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ''
    if parsed.scheme != 'https' or not parsed.hostname or not (
            parsed.hostname == 'kiwi.com' or parsed.hostname.endswith('.kiwi.com')):
        return ''
    return value


def search_kiwi_flights(origin, destination, travel_date, adults, cabin='1', stops='0',
                        currency='INR', earliest=0, latest=23):
    arguments = {'flyFrom': origin.strip(), 'flyTo': destination.strip(),
                 'departureDate': travel_date.strftime('%d/%m/%Y'), 'adults': adults,
                 'cabinClass': CABINS.get(cabin, 'M'), 'currency': currency,
                 'sort': 'price'}
    if stops in ('1', '2'):
        arguments['max_sector_stopovers'] = 0 if stops == '1' else 1
    if earliest or latest != 23:
        arguments.update({'dtime_from': earliest, 'dtime_to': latest})
    result = cached('kiwi_flights', arguments, lambda: call_search(arguments), 600)
    searched_from, searched_to = origin, destination
    if not result['itineraries'] and not (re.fullmatch(r'[A-Za-z]{3}', origin) and re.fullmatch(r'[A-Za-z]{3}', destination)):
        try:
            searched_from = cached('nearby_airport', [origin], lambda: nearest_airport_name(origin), 86400)
            searched_to = cached('nearby_airport', [destination], lambda: nearest_airport_name(destination), 86400)
        except TravelSearchError:
            pass
        else:
            retry = {**arguments, 'flyFrom': searched_from, 'flyTo': searched_to}
            result = cached('kiwi_flights', retry, lambda: call_search(retry), 600)

    options = []
    for item in result['itineraries']:
        if not isinstance(item, dict):
            continue
        price, leg = item.get('price'), item.get('outbound') or {}
        if isinstance(price, bool) or not isinstance(price, (int, float)) or not isinstance(leg, dict):
            continue
        route = leg.get('route') or []
        segments = leg.get('segments') or []
        if not isinstance(route, list) or not isinstance(segments, list):
            continue
        airlines = ', '.join(dict.fromkeys(str(segment.get('carrierName', '')) for segment in segments
                                          if isinstance(segment, dict) and segment.get('carrierName')))[:160]
        duration = leg.get('durationSeconds')
        options.append({'price': price, 'currency': result.get('currency') or currency,
                        'airline': airlines or 'Flight',
                        'departure': leg.get('departureTime') or '', 'arrival': leg.get('arrivalTime') or '',
                        'duration': round(duration / 60) if isinstance(duration, (int, float)) else None,
                        'stops': leg.get('stops') if isinstance(leg.get('stops'), int) else max(0, len(route)-2),
                        'from_code': route[0] if route else '', 'to_code': route[-1] if route else '',
                        'book_url': safe_booking_url(item.get('bookingUrl'))})
    return {'from_name': searched_from, 'to_name': searched_to,
            'results': sorted(options, key=lambda row: row['price'])[:30], 'source': 'kiwi'}
