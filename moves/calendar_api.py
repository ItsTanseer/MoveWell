"""Google Calendar OAuth and idempotent event synchronization."""
import base64
import hashlib
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.utils import timezone

from .models import Appointment, CalendarConnection

SCOPE = 'https://www.googleapis.com/auth/calendar.events'
AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
EVENTS_URL = 'https://www.googleapis.com/calendar/v3/calendars/primary/events'


class CalendarError(Exception):
    pass


def configured():
    return bool(settings.GOOGLE_CALENDAR_CLIENT_ID and settings.GOOGLE_CALENDAR_CLIENT_SECRET
                and settings.GOOGLE_CALENDAR_REDIRECT_URI)


def cipher():
    secret = settings.CALENDAR_TOKEN_KEY or settings.SECRET_KEY
    key = base64.urlsafe_b64encode(hashlib.sha256(('movewell-calendar-v1:' + secret).encode()).digest())
    return Fernet(key)


def encrypt_token(value):
    return cipher().encrypt(value.encode()).decode()


def decrypt_token(value):
    try:
        return cipher().decrypt(value.encode()).decode()
    except (InvalidToken, ValueError) as exc:
        raise CalendarError('Calendar connection could not be read. Reconnect Google Calendar.') from exc


def authorization_url(state):
    return AUTH_URL + '?' + urlencode({
        'client_id': settings.GOOGLE_CALENDAR_CLIENT_ID,
        'redirect_uri': settings.GOOGLE_CALENDAR_REDIRECT_URI,
        'response_type': 'code', 'scope': SCOPE, 'access_type': 'offline',
        'prompt': 'consent', 'state': state,
    })


def token_exchange(values):
    body = urlencode(values).encode()
    try:
        with urlopen(Request(TOKEN_URL, data=body, headers={
                'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'},
                method='POST'), timeout=15) as response:
            data = json.loads(response.read(100000))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        raise CalendarError('Google Calendar authorization failed. Try connecting again.') from exc
    if not isinstance(data, dict) or not data.get('access_token'):
        raise CalendarError('Google Calendar did not return an access token. Try connecting again.')
    return data


def event_id(appointment):
    # Google accepts lowercase a-v and digits 0-9; hex is inside that alphabet.
    seed = f'{settings.SECRET_KEY}:appointment:{appointment.pk}'.encode()
    return 'mv' + hashlib.sha256(seed).hexdigest()[:48]


def event_payload(appointment):
    move = appointment.move
    description = 'Saved from MoveWell.'
    if appointment.booking_reference:
        description += '\nBooking reference: ' + appointment.booking_reference
    if appointment.all_day:
        # Date fields must use the move's local calendar dates, not UTC dates.
        from zoneinfo import ZoneInfo
        local = ZoneInfo(move.timezone)
        start = {'date': appointment.starts_at.astimezone(local).date().isoformat()}
        end = {'date': appointment.ends_at.astimezone(local).date().isoformat()}
    else:
        from zoneinfo import ZoneInfo
        local = ZoneInfo(move.timezone)
        start = {'dateTime': appointment.starts_at.astimezone(local).isoformat(), 'timeZone': move.timezone}
        end = {'dateTime': appointment.ends_at.astimezone(local).isoformat(), 'timeZone': move.timezone}
    return {'id': appointment.external_event_id or event_id(appointment),
            'summary': appointment.title, 'description': description,
            'start': start, 'end': end,
            'extendedProperties': {'private': {'movewell_appointment_id': str(appointment.pk)}}}


class CalendarClient:
    def __init__(self, connection):
        self.connection = connection
        self.access_token = None

    def refresh(self):
        data = token_exchange({'client_id': settings.GOOGLE_CALENDAR_CLIENT_ID,
                               'client_secret': settings.GOOGLE_CALENDAR_CLIENT_SECRET,
                               'refresh_token': decrypt_token(self.connection.encrypted_refresh_token),
                               'grant_type': 'refresh_token'})
        self.access_token = data['access_token']

    def request(self, method, url, body=None):
        if not self.access_token:
            self.refresh()
        encoded = json.dumps(body).encode() if body is not None else None
        for attempt in range(2):
            request = Request(url, data=encoded, method=method,
                              headers={'Authorization': 'Bearer ' + self.access_token,
                                       'Accept': 'application/json', 'Content-Type': 'application/json'})
            try:
                with urlopen(request, timeout=15) as response:
                    raw = response.read(1000000)
                    return response.status, json.loads(raw) if raw else {}
            except HTTPError as exc:
                if exc.code == 401 and attempt == 0:
                    self.refresh()
                    continue
                if exc.code in (404, 409):
                    return exc.code, {}
                if exc.code in (401, 403):
                    raise CalendarError('Google Calendar access was denied. Reconnect your calendar.') from exc
                raise CalendarError('Google Calendar could not save the event. Try Sync now later.') from exc
            except (URLError, TimeoutError, OSError, ValueError) as exc:
                raise CalendarError('Google Calendar is unavailable. Try Sync now later.') from exc
        raise CalendarError('Google Calendar access was denied. Reconnect your calendar.')


def sync_appointment(appointment, client, force=False):
    if not appointment.confirmed:
        if appointment.external_event_id:
            status, _ = client.request('DELETE', EVENTS_URL + '/' + quote(appointment.external_event_id))
            if status not in (204, 404):
                raise CalendarError('Google Calendar could not remove the canceled event.')
            appointment.external_event_id = ''
            appointment.calendar_hash = ''
            appointment.last_synced_at = timezone.now()
            appointment.sync_error = ''
            appointment.save(update_fields=['external_event_id', 'calendar_hash', 'last_synced_at', 'sync_error'])
            return 'removed'
        return 'unchanged'
    payload = event_payload(appointment)
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    if not force and appointment.external_event_id and appointment.calendar_hash == fingerprint:
        return 'unchanged'
    identifier = payload['id']
    if appointment.external_event_id:
        status, _ = client.request('PUT', EVENTS_URL + '/' + quote(identifier), payload)
        if status == 404:
            status, _ = client.request('POST', EVENTS_URL, payload)
    else:
        status, _ = client.request('POST', EVENTS_URL, payload)
        if status == 409:
            status, _ = client.request('PUT', EVENTS_URL + '/' + quote(identifier), payload)
    if status not in (200, 201):
        raise CalendarError('Google Calendar could not save the event. Try Sync now later.')
    appointment.external_event_id = identifier
    appointment.calendar_hash = fingerprint
    appointment.last_synced_at = timezone.now()
    appointment.sync_error = ''
    appointment.save(update_fields=['external_event_id', 'calendar_hash', 'last_synced_at', 'sync_error'])
    return 'saved'


def sync_one_if_connected(appointment):
    connection = CalendarConnection.objects.filter(owner=appointment.move.owner).first()
    if not connection:
        return None
    try:
        return sync_appointment(appointment, CalendarClient(connection))
    except CalendarError as exc:
        appointment.sync_error = str(exc)
        appointment.save(update_fields=['sync_error'])
        return 'failed'


def sync_move(move, force=False):
    connection = CalendarConnection.objects.filter(owner=move.owner).first()
    if not connection:
        raise CalendarError('Connect Google Calendar first.')
    client = CalendarClient(connection)
    counts = {'saved': 0, 'removed': 0, 'unchanged': 0, 'failed': 0}
    for appointment in Appointment.objects.filter(move=move).order_by('pk'):
        try:
            result = sync_appointment(appointment, client, force=force)
        except CalendarError as exc:
            appointment.sync_error = str(exc)
            appointment.save(update_fields=['sync_error'])
            result = 'failed'
        counts[result] += 1
    return counts
