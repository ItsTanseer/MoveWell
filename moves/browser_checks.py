"""Optional real-browser acceptance test; run explicitly (see Phase 3 guide)."""
import os
import secrets
import shutil
import subprocess
from datetime import timedelta
from unittest.mock import patch
from pathlib import Path

from django.contrib.auth.models import User
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from django.utils import timezone
from .models import Move


class WeekThreeBrowserChecks(StaticLiveServerTestCase):
    def test_complete_planning_workflow(self):
        password = secrets.token_urlsafe(24)
        User.objects.create_user('browser-check', password=password)
        project = Path(__file__).resolve().parent.parent
        environment = {**os.environ, 'APP_URL': self.live_server_url,
                       'TEST_USERNAME': 'browser-check', 'TEST_PASSWORD': password}
        node = os.getenv('NODE_BINARY') or shutil.which('node')
        self.assertTrue(node, 'Set NODE_BINARY or install Node.js for this optional browser test.')
        result = subprocess.run([node, str(project / 'scripts/browser-check.cjs')],
                                cwd=project, env=environment, capture_output=True,
                                text=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        print(result.stdout)

    @override_settings(GOOGLE_PLACES_API_KEY='test-only-fake-key')
    def test_provider_search_workflow_with_mocked_google(self):
        password = secrets.token_urlsafe(24)
        user = User.objects.create_user('provider-browser', password=password)
        move = Move.objects.create(owner=user,title='Browser provider move',move_date=timezone.localdate()+timedelta(days=30),
                                   origin='Test A',destination='Test B',home_size='2bed',budget=10000)
        fixture = {'place_id':'ChIJ_browser_fixture','name':'Fictional provider fixture','address':'Fictional test city',
                   'contact_url':'https://www.google.com/maps','attributions':[],'closed':False}
        project = Path(__file__).resolve().parent.parent
        environment = {**os.environ,'APP_URL':self.live_server_url,'TEST_USERNAME':user.username,
                       'TEST_PASSWORD':password,'TEST_MOVE_ID':str(move.pk)}
        node = os.getenv('NODE_BINARY') or shutil.which('node')
        with patch('moves.provider_views.search_providers',return_value=[fixture]), patch('moves.provider_views.provider_details',return_value=fixture):
            result = subprocess.run([node,str(project/'scripts/provider-browser-check.cjs')],cwd=project,env=environment,
                                    capture_output=True,text=True,timeout=120)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        print(result.stdout)
