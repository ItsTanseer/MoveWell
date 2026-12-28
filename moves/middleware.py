from django.http import HttpResponse
from .usage import consume


class UsageLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        route = request.path
        try:
            if request.method == 'POST' and route.startswith('/accounts/'):
                if route.endswith('/login/'):
                    consume('login:' + request.POST.get('username', '').strip().casefold(), 20, 3600)
                elif route.endswith('/register/'):
                    consume('registrations', 50, 86400)
            if request.user.is_authenticated:
                if request.method == 'POST' and (route.endswith('/plan/') or (route.endswith('/replan/') and request.POST.get('engine') == 'local_ai')):
                    consume(f'ai-user:{request.user.pk}', 5, 86400)
                if '/search/' in route or '/stations/' in route or route.endswith('/live/'):
                    consume(f'search-user:{request.user.pk}', 100, 3600)
        except ValueError:
            response = HttpResponse('Usage limit reached. Please try again later.', status=429)
            response['Retry-After'] = '3600'
            return response
        return self.get_response(request)
