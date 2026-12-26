from datetime import timedelta
from unittest.mock import MagicMock, patch
from django.test import TestCase,Client,override_settings
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from django.core.exceptions import ValidationError
from .models import Move,Appointment
class MoveTests(TestCase):
    def setUp(self):
        self.a=User.objects.create_user('alice',password='SecureExample!492')
        self.b=User.objects.create_user('bob',password='SecureExample!493')
        self.data={'title':'A new chapter','move_date':str(timezone.localdate()+timedelta(days=30)),'timezone':'Asia/Kolkata','origin':'10 First Street','destination':'20 Second Street','home_size':'2bed','budget':'25000','currency':'INR','needs_movers':'on'}
        self.client.force_login(self.a)
    def test_create_and_edit(self):
        self.assertEqual(self.client.post(reverse('move_create'),self.data).status_code,302)
        move=Move.objects.get(); self.assertEqual(move.owner,self.a)
        self.data['title']='Updated'; self.client.post(reverse('move_edit',args=[move.pk]),self.data)
        move.refresh_from_db(); self.assertEqual(move.title,'Updated')
    def test_pin_is_optional_and_saved_location_clears_when_address_changes(self):
        self.assertContains(self.client.get(reverse('move_create')), 'Drop a pin on map', count=2)
        data={**self.data,'origin_lat':'25.601234','origin_lng':'85.123456','origin_pin_selected':'1'}
        self.assertEqual(self.client.post(reverse('move_create'),data).status_code,302)
        move=Move.objects.get()
        self.assertEqual(str(move.origin_lat),'25.601234')
        self.client.post(reverse('move_edit',args=[move.pk]),{**self.data,'origin':'New pickup point','origin_lat':'25.601234','origin_lng':'85.123456'})
        move.refresh_from_db()
        self.assertIsNone(move.origin_lat)
        self.assertEqual(move.origin,'New pickup point')
    @patch('moves.location.urlopen')
    def test_pin_address_lookup_fills_form_without_repeated_external_request(self, transport):
        response=MagicMock()
        response.read.return_value=b'{"display_name":"Patna, Bihar, India"}'
        transport.return_value.__enter__.return_value=response
        url=reverse('reverse_address')+'?lat=25.600000&lng=85.100000'
        first=self.client.get(url)
        self.assertEqual(first.status_code,200)
        self.assertEqual(first.json()['address'],'Patna, Bihar, India')
        self.assertEqual(self.client.get(url).json()['address'],'Patna, Bihar, India')
        transport.assert_called_once()
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(url).status_code,200)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code,302)
    def test_owner_cannot_be_spoofed(self):
        self.client.post(reverse('move_create'),{**self.data,'owner':self.b.pk})
        self.assertEqual(Move.objects.get().owner,self.a)
    def test_private_dashboard_and_objects(self):
        self.client.post(reverse('move_create'),self.data); move=Move.objects.get()
        self.client.force_login(self.b)
        self.assertNotContains(self.client.get('/'),'A new chapter')
        self.assertEqual(self.client.get(reverse('move_detail',args=[move.pk])).status_code,404)
        self.assertEqual(self.client.post(reverse('move_edit',args=[move.pk]),{**self.data,'title':'stolen'}).status_code,404)
        move.refresh_from_db(); self.assertEqual(move.title,'A new chapter')
    def test_invalid_input(self):
        for field,value in [('budget','-1'),('timezone','Fake/Zone'),('move_date','2000-01-01'),('destination',self.data['origin']),('home_size','castle')]:
            with self.subTest(field=field):
                response=self.client.post(reverse('move_create'),{**self.data,field:value})
                self.assertEqual(response.status_code,200); self.assertFalse(Move.objects.exists())
    def test_pages_render(self):
        self.assertContains(self.client.get('/'),'Make<br>your<br><em>move.</em>')
        self.assertContains(self.client.get(reverse('move_create')),'Where to next')
        self.client.post(reverse('move_create'),self.data)
        self.assertContains(self.client.get(reverse('move_detail',args=[Move.objects.get().pk])),'25000')
    def test_navigation_tracks_sections_and_related_pages(self):
        self.assertEqual(self.client.get('/').context['active_top_nav'], 'moves')
        self.assertEqual(self.client.get(reverse('move_create')).context['active_top_nav'], 'new')
        self.client.post(reverse('move_create'),self.data)
        move = Move.objects.get()
        for route, section in [
            ('move_detail', 'overview'), ('move_edit', 'overview'),
            ('task_timeline', 'checklist'), ('provider_list', 'services'),
            ('travel_list', 'your_tickets'), ('move_calendar', 'calendar'),
            ('replan_start', 'review_plan'),
        ]:
            with self.subTest(route=route):
                response = self.client.get(reverse(route, args=[move.pk]))
                self.assertEqual(response.context['active_move_nav'], section)
                self.assertContains(response, 'aria-current="location"')
    def test_anonymous_redirect(self):
        self.client.logout(); self.assertEqual(self.client.get('/').status_code,302)
    def test_register_login_logout(self):
        self.client.logout()
        response=self.client.post(reverse('register'),{'username':'charlie','password1':'StrongExample!997','password2':'StrongExample!997'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.client.get(reverse('logout')).status_code,405)
        self.client.post(reverse('logout')); self.assertEqual(self.client.get('/').status_code,302)
        self.assertEqual(self.client.post(reverse('login'),{'username':'charlie','password':'StrongExample!997'}).status_code,302)
    def test_csrf(self):
        client=Client(enforce_csrf_checks=True); client.force_login(self.a)
        self.assertEqual(client.post(reverse('move_create'),self.data).status_code,403)
    def test_appointment_duration(self):
        self.client.post(reverse('move_create'),self.data)
        now=timezone.now()
        appointment=Appointment(move=Move.objects.get(),title='Pickup',starts_at=now,ends_at=now-timedelta(hours=1))
        with self.assertRaises(ValidationError): appointment.full_clean()
