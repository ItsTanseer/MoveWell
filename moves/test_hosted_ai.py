import json
from unittest.mock import MagicMock, patch
from django.test import TestCase, override_settings, RequestFactory
from django.contrib.auth.models import User
from django.http import HttpResponse
from .ai import openrouter_json
from .usage import consume
from .models import UsageCounter


@override_settings(OPENROUTER_API_KEY='test-only', OPENROUTER_MODEL='google/gemma-4-31b-it:free', AI_DAILY_LIMIT=2)
class HostedAITests(TestCase):
    def test_plan_requests_are_limited_without_an_engine_field(self):
        from .middleware import UsageLimitMiddleware
        owner = User.objects.create_user('limit-user')
        middleware = UsageLimitMiddleware(lambda request: HttpResponse('ok'))
        factory = RequestFactory()
        for _ in range(5):
            request = factory.post('/moves/1/plan/', {})
            request.user = owner
            self.assertEqual(middleware(request).status_code, 200)
        request = factory.post('/moves/1/plan/', {})
        request.user = owner
        self.assertEqual(middleware(request).status_code, 429)
    @patch('moves.ai.urlopen')
    def test_free_only_json_request_and_finished_response(self, transport):
        response = MagicMock()
        response.read.return_value = json.dumps({'choices': [{'finish_reason': 'stop', 'message': {'content': '{"summary":"ok"}'}}]}).encode()
        transport.return_value.__enter__.return_value = response
        self.assertEqual(json.loads(openrouter_json([{'role': 'user', 'content': 'Example'}], {}))['summary'], 'ok')
        payload = json.loads(transport.call_args.args[0].data)
        self.assertEqual(payload['provider']['max_price'], {'prompt': 0, 'completion': 0})
        self.assertEqual(payload['model'], 'google/gemma-4-31b-it:free')
        self.assertNotIn('models', payload)

    @override_settings(OPENROUTER_MODEL='paid/model')
    @patch('moves.ai.urlopen')
    def test_paid_model_blocked_before_network(self, transport):
        with self.assertRaises(ValueError): openrouter_json([], {})
        transport.assert_not_called()
        self.assertFalse(UsageCounter.objects.exists())

    def test_database_budget_survives_multiple_calls(self):
        consume('example', 2, 86400)
        consume('example', 2, 86400)
        with self.assertRaises(ValueError): consume('example', 2, 86400)
        self.assertEqual(UsageCounter.objects.get().count, 2)

    @patch('moves.ai.urlopen')
    def test_truncated_output_rejected_without_retry(self, transport):
        response = MagicMock()
        response.read.return_value = b'{"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}'
        transport.return_value.__enter__.return_value = response
        with self.assertRaises(ValueError): openrouter_json([], {})
        self.assertEqual(transport.call_count, 1)

    @override_settings(AI_PROVIDER='openrouter')
    @patch('moves.planning._refine_locally')
    def test_hosted_planning_uses_one_request_for_multiple_notes(self, refine):
        from .planning import refine_locally
        move = MagicMock(access_notes='First requirement. Second requirement.')
        plan = MagicMock()
        refine_locally(move, plan)
        refine.assert_called_once_with(move, plan)
