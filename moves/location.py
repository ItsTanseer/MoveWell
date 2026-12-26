"""Small, throttled reverse lookup for a pin explicitly chosen by a user."""
import json
import math
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .usage import consume


@login_required
@require_GET
def reverse_address(request):
    try:
        lat, lng = float(request.GET['lat']), float(request.GET['lng'])
        if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return JsonResponse({'error': 'Invalid map point.'}, status=400)
    # A shared cache and a conservative global limit protect the public service.
    key = f'move-reverse:{lat:.5f}:{lng:.5f}'
    cached = cache.get(key)
    if cached is not None:
        return JsonResponse({'address': cached})
    try:
        consume('nominatim-reverse', 1, 2)
    except ValueError:
        return JsonResponse({'error': 'Address lookup is busy.'}, status=429)
    params = urlencode({'format': 'jsonv2', 'lat': f'{lat:.6f}', 'lon': f'{lng:.6f}', 'zoom': 18, 'addressdetails': 0})
    url = 'https://nominatim.openstreetmap.org/reverse?' + params
    req = Request(url, headers={
        'User-Agent': 'MoveWell/1.0 (+https://movewell-wadd.onrender.com/)',
        'Referer': 'https://movewell-wadd.onrender.com/',
        'Accept': 'application/json',
    })
    try:
        with urlopen(req, timeout=8) as response:
            result = json.loads(response.read(20001))
        address = result.get('display_name', '').strip()[:300]
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, TypeError):
        address = ''
    if address:
        cache.set(key, address, 86400)
    return JsonResponse({'address': address})
