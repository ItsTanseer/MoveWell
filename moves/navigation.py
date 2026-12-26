"""The current destination for the shared navigation."""
from django.conf import settings


def navigation_state(request):
    route = getattr(getattr(request, 'resolver_match', None), 'url_name', None) or ''
    if not request.user.is_authenticated:
        top = route if route in {'login', 'register'} else ''
    elif route in {'privacy', 'terms'}:
        top = ''
    else:
        top = 'new' if route == 'move_create' else 'moves'

    if route in {'move_detail', 'move_edit'}:
        section = 'overview'
    elif route.startswith(('task_', 'plan_')):
        section = 'checklist'
    elif route.startswith(('provider_', 'request_', 'reply_')):
        section = 'services'
    elif route in {'travel_search', 'travel_station_suggestions', 'travel_flight_options'}:
        section = 'find_tickets'
    elif route.startswith('travel_'):
        section = 'your_tickets'
    elif route == 'move_calendar' or route.startswith(('appointment_', 'calendar_')):
        section = 'calendar'
    elif route.startswith('replan_'):
        section = 'review_plan'
    else:
        section = ''
    return {'active_top_nav': top, 'active_move_nav': section, 'hosted_ai': settings.AI_PROVIDER == 'openrouter'}
