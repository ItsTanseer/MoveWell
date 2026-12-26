"""Zero-price hosted inference. No retries or paid model fallback."""
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from django.conf import settings


def openrouter_json(messages, schema):
    if not settings.OPENROUTER_API_KEY:
        raise ValueError('OpenRouter is not configured')
    if settings.OPENROUTER_MODEL != 'google/gemma-4-31b-it:free':
        raise ValueError('Only the approved free model is enabled')
    from .usage import consume
    consume('openrouter', settings.AI_DAILY_LIMIT, 86400)
    payload = {'model': settings.OPENROUTER_MODEL, 'messages': [
        {'role': 'system', 'content': 'Return only a JSON object matching this schema: ' + json.dumps(schema)},
        *messages], 'response_format': {'type': 'json_object'}, 'temperature': 0,
        'max_tokens': 4000, 'provider': {'max_price': {'prompt': 0, 'completion': 0}},
        'reasoning': {'enabled': False}}
    request = Request('https://openrouter.ai/api/v1/chat/completions',
        data=json.dumps(payload).encode(), headers={'Authorization': 'Bearer ' + settings.OPENROUTER_API_KEY,
        'Content-Type': 'application/json', 'X-Title': 'MoveWell'}, method='POST')
    try:
        with urlopen(request, timeout=settings.AI_TIMEOUT) as response:
            raw = response.read(200001)
        if len(raw) > 200000:
            raise ValueError('Response too large')
        data = json.loads(raw)
        choice = data['choices'][0]
        if choice.get('finish_reason') != 'stop':
            raise ValueError('Incomplete model response')
        content = choice['message']['content']
        if not isinstance(content, str):
            raise ValueError('Missing model response')
        return content
    except (HTTPError, URLError, OSError, KeyError, IndexError, TypeError) as exc:
        raise ValueError('AI service unavailable or free quota exhausted') from exc
