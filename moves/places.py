"""Small server-side Places API (New) adapter. No directory cache."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from django.conf import settings

FIELDS = 'id,displayName,formattedAddress,googleMapsUri,businessStatus,attributions'
CONTACT_FIELDS = FIELDS + ',websiteUri,nationalPhoneNumber,internationalPhoneNumber'
PLACE_ID = re.compile(r'^[A-Za-z0-9_-]{1,255}$')


class PlacesError(Exception):
    pass


def safe_url(value):
    if not isinstance(value, str) or len(value) > 2000:
        return ''
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
            return ''
        return value
    except ValueError:
        return ''


def request_json(path, fields, body=None):
    if not settings.GOOGLE_PLACES_API_KEY:
        raise PlacesError('Google search is not configured yet. Add a Maps API key in .env, or add a provider manually.')
    request = Request('https://places.googleapis.com/v1/' + path,
                      data=json.dumps(body).encode() if body is not None else None,
                      headers={'X-Goog-Api-Key': settings.GOOGLE_PLACES_API_KEY,
                               'X-Goog-FieldMask': fields, 'Content-Type': 'application/json'},
                      method='POST' if body is not None else 'GET')
    try:
        with urlopen(request, timeout=settings.GOOGLE_PLACES_TIMEOUT) as response:
            raw = response.read(256001)
        if len(raw) > 256000:
            raise ValueError('Response too large')
        result = json.loads(raw)
        if not isinstance(result, dict) or 'error' in result:
            raise ValueError('Unexpected response')
        return result
    except HTTPError as exc:
        if exc.code in (401, 403):
            message = 'Google rejected the request. Check your key, Places API (New) access, key restrictions and account setup.'
        elif exc.code == 429:
            message = 'Google search quota has been reached. Try later or add a provider manually.'
        elif exc.code == 404:
            message = 'This Google listing is no longer available. Open its Maps link or find a replacement.'
        else:
            message = 'Google search is temporarily unavailable. Try later or add a provider manually.'
        raise PlacesError(message) from exc
    except (URLError, TimeoutError, OSError, ValueError, TypeError) as exc:
        raise PlacesError('Google search could not return usable results. Check your connection and try again, or add a provider manually.') from exc


def normalize_place(item):
    if not isinstance(item, dict):
        return None
    place_id = item.get('id', '')
    display = item.get('displayName', {})
    name = display.get('text', '') if isinstance(display, dict) else ''
    if not isinstance(place_id, str) or not PLACE_ID.fullmatch(place_id) or not isinstance(name, str) or not name.strip():
        return None
    attributions = []
    for entry in item.get('attributions', []) if isinstance(item.get('attributions', []), list) else []:
        if isinstance(entry, dict) and isinstance(entry.get('provider'), str):
            attributions.append({'name': entry['provider'][:200], 'url': safe_url(entry.get('providerUri', ''))})
    website = safe_url(item.get('websiteUri', ''))
    return {'place_id': place_id, 'name': name[:200],
            'address': item.get('formattedAddress', '') if isinstance(item.get('formattedAddress', ''), str) else '',
            'contact_url': safe_url(item.get('googleMapsUri', '')),
            'closed': item.get('businessStatus') in ('CLOSED_PERMANENTLY', 'CLOSED_TEMPORARILY'),
            'attributions': attributions,
            'website': website, 'website_host': urlsplit(website).hostname or '' if website else '',
            'phone': next((value for value in (item.get('internationalPhoneNumber'), item.get('nationalPhoneNumber'))
                           if isinstance(value, str) and value.strip()), '')}


def search_providers(service, location):
    queries = {'mover': 'moving companies', 'cleaner': 'house cleaning services',
               'transport': 'goods transport services', 'packer': 'packing services for moving',
               'storage': 'self storage facilities', 'handyman': 'furniture assembly handyman services'}
    if service not in queries:
        raise PlacesError('Choose a supported service.')
    query = queries[service] + ' in ' + location
    result = request_json('places:searchText', ','.join('places.' + field for field in CONTACT_FIELDS.split(',')),
                          {'textQuery': query, 'pageSize': 10, 'languageCode': 'en'})
    items = result.get('places', [])
    if not isinstance(items, list):
        raise PlacesError('Google returned an invalid search response. Please try again.')
    places, seen = [], set()
    for item in items[:10]:
        place = normalize_place(item)
        if place and not place['closed'] and place['place_id'] not in seen:
            seen.add(place['place_id'])
            places.append(place)
    return places


def provider_details(place_id, include_contact=False):
    if not PLACE_ID.fullmatch(place_id or ''):
        raise PlacesError('This saved Google place ID is invalid.')
    place = normalize_place(request_json('places/' + quote(place_id, safe=''), CONTACT_FIELDS if include_contact else FIELDS))
    if not place or place['place_id'] != place_id:
        raise PlacesError('Google could not return this saved listing.')
    return place
