import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

from django.contrib.auth.models import User
from django.core import signing
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .dashboard import dashboard_summary
from .models import Move, Provider, Task
from .places import PlacesError, provider_details, search_providers
from .provider_views import TOKEN_SALT


class FeatureSetup(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('feature-owner')
        cls.other = User.objects.create_user('feature-other')
        cls.move = Move.objects.create(owner=cls.owner, title='Test move', move_date=timezone.localdate()+timedelta(days=20),
            timezone='UTC', origin='Old address private', destination='New address private', home_size='2bed', budget=1000, currency='INR')

    def setUp(self):
        self.client.force_login(self.owner)


class DashboardTests(FeatureSetup):
    def test_budget_unknown_zero_currency_and_archived_costs(self):
        for title,cost,currency,status,archived in [('A','600','INR','planned',False),('B','500','INR','confirmed',False),
            ('Free','0','INR','planned',False),('Unknown',None,'','planned',False),('USD','100','USD','planned',False),('Old','9999','INR','planned',True)]:
            Task.objects.create(move=self.move,title=title,estimated_cost=cost,estimate_currency=currency,status=status,is_archived=archived)
        summary=dashboard_summary(self.move,list(self.move.tasks.prefetch_related('dependencies')))
        self.assertEqual(summary['budget_estimated'],Decimal('1100'))
        self.assertEqual(summary['budget_remaining'],Decimal('-100'))
        self.assertEqual(summary['budget_over'],Decimal('100'))
        self.assertEqual(summary['budget_missing'],1)
        self.assertEqual(summary['budget_mismatched'],1)
        self.assertEqual(summary['budget_confirmed_estimates'],Decimal('500'))
        self.move.currency='USD'
        self.assertEqual(dashboard_summary(self.move,list(self.move.tasks.all()))['budget_estimated'],Decimal('100'))

    def test_next_action_skips_blocked_completed_and_archived(self):
        now=timezone.localdate()
        ready=Task.objects.create(move=self.move,title='Follow up',due_date=now,status='waiting')
        blocked=Task.objects.create(move=self.move,title='Blocked',due_date=now-timedelta(days=1)); blocked.dependencies.add(ready)
        Task.objects.create(move=self.move,title='Done',status='completed',due_date=now-timedelta(days=2))
        Task.objects.create(move=self.move,title='Archived',is_archived=True,due_date=now-timedelta(days=3))
        summary=dashboard_summary(self.move,list(self.move.tasks.prefetch_related('dependencies')))
        self.assertEqual(summary['next_task'],ready)
        self.assertEqual(summary['next_action'],'Follow up on')
        self.assertEqual(summary['overdue_count'],1)
        self.assertEqual(summary['blocked_count'],1)
        self.assertEqual(summary['completed_count'],1)

    def test_filters_htmx_and_no_javascript(self):
        Task.objects.create(move=self.move,title='Waiting sample',status='waiting')
        Task.objects.create(move=self.move,title='Complete sample',status='completed')
        url=reverse('task_timeline',args=[self.move.pk])
        response=self.client.get(url,{'filter':'waiting'},HTTP_HX_REQUEST='true')
        self.assertContains(response,'Waiting sample')
        self.assertNotContains(response,'Complete sample')
        self.assertNotContains(response,'<!doctype')
        self.assertEqual(response.context['task_count'],2)
        self.assertContains(self.client.get(url,{'filter':'completed'}),'<!doctype')
        self.assertEqual(len(self.client.get(url,{'filter':'invalid'}).context['tasks']),2)

    def test_estimate_form_validation_and_persistence(self):
        url=reverse('task_create',args=[self.move.pk])
        payload={'title':'Boxes','status':'planned','estimated_cost':'250.50','estimate_currency':'INR'}
        self.assertEqual(self.client.post(url,payload).status_code,302)
        self.assertEqual(Task.objects.get().estimated_cost,Decimal('250.50'))
        for amount,currency in [('-1','INR'),('25',''),('25','BAD'),('12.345','INR')]:
            response=self.client.post(url,{**payload,'title':'Invalid','estimated_cost':amount,'estimate_currency':currency})
            self.assertEqual(response.status_code,200)
        self.assertEqual(Task.objects.count(),1)

    def test_custom_task_does_not_label_first_generation_refresh(self):
        Task.objects.create(move=self.move,title='Custom')
        response=self.client.get(reverse('move_detail',args=[self.move.pk]))
        self.assertContains(response,'Generate plan'); self.assertNotContains(response,'>Refresh plan<')

    def test_dashboard_is_private_and_overview_renders(self):
        Task.objects.create(move=self.move,title='My next step')
        self.assertContains(self.client.get('/'),'My next step')
        detail = self.client.get(reverse('move_detail', args=[self.move.pk]))
        self.assertContains(detail, 'Services</a>')
        self.assertNotContains(detail, 'Find and book providers')
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get('/'),'My next step')
        self.assertEqual(self.client.get(reverse('task_timeline',args=[self.move.pk])).status_code,404)

    def test_htmx_status_updates_summary(self):
        task=Task.objects.create(move=self.move,title='Pay for boxes',estimated_cost=20,estimate_currency='INR')
        response=self.client.post(reverse('task_status',args=[self.move.pk,task.pk]),{'status':'completed','filter':'planned'},HTTP_HX_REQUEST='true')
        self.assertContains(response,'All active tasks are complete')
        self.assertEqual(response.context['completed_count'],1)
        self.assertEqual(response.context['budget_estimated'],Decimal('20'))


class ProviderTests(FeatureSetup):
    def test_search_area_has_map_picker(self):
        page = self.client.get(reverse('provider_search', args=[self.move.pk]))
        self.assertContains(page, 'data-pin-open="location"')
        self.assertContains(page, 'data-reverse-url=')
    def manual(self):
        return Provider.objects.create(move=self.move,name='My movers',contact_url='https://example.com/contact',service_type='mover')

    def test_booking_handoff_and_confirmation_are_owner_scoped(self):
        provider = self.manual()
        url = reverse('provider_booking', args=[self.move.pk, provider.pk])
        self.assertContains(self.client.get(url), 'Open provider website')
        self.assertContains(self.client.get(reverse('provider_list', args=[self.move.pk])), 'Contact and book')
        self.assertContains(self.client.post(url, {'booking_status': 'confirmed'}), 'enter the agreed time or a confirmation reference')
        provider.refresh_from_db()
        self.assertEqual(provider.booking_status, 'considering')
        self.assertEqual(self.client.post(url, {'booking_status': 'confirmed', 'booking_reference': 'ABC-123',
            'booking_time': '2026-12-28T12:00', 'agreed_price': '500'}).status_code, 302)
        provider.refresh_from_db()
        self.assertEqual(provider.booking_status, 'confirmed')
        self.assertEqual(provider.booking_reference, 'ABC-123')
        self.assertEqual(provider.agreed_price, Decimal('500'))
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {'booking_status': 'considering'}).status_code, 404)

    def token(self,**changes):
        return signing.dumps({'move':self.move.pk,'owner':self.owner.pk,'service':'mover','place':'ChIJ_example','name':'Example mover',**changes},salt=TOKEN_SALT)

    def test_manual_create_edit_source_and_ownership(self):
        payload={'name':'Helpful movers','contact_url':'https://example.com','service_type':'mover','source_note':'Friend','notes':'Ask about stairs',
                 'move':999,'source':'google_places','place_id':'forged'}
        self.assertEqual(self.client.post(reverse('provider_create',args=[self.move.pk]),payload).status_code,302)
        provider=Provider.objects.get()
        self.assertEqual(provider.move,self.move); self.assertEqual(provider.source,'manual'); self.assertIsNone(provider.place_id)
        self.client.post(reverse('provider_edit',args=[self.move.pk,provider.pk]),{**payload,'notes':'Updated'})
        provider.refresh_from_db(); self.assertEqual(provider.notes,'Updated')
        self.assertContains(self.client.get(reverse('provider_list',args=[self.move.pk])),'Helpful movers')

    def test_manual_duplicate_and_invalid_contact_rejected(self):
        provider=self.manual()
        url=reverse('provider_create',args=[self.move.pk])
        payload={'name':provider.name,'contact_url':provider.contact_url,'service_type':'mover'}
        self.assertContains(self.client.post(url,payload),'already saved')
        for contact in ['javascript:alert(1)','https://user:password@example.com','file:///C:/private']:
            self.assertEqual(self.client.post(url,{**payload,'name':'Other','contact_url':contact}).status_code,200)
        self.assertEqual(Provider.objects.count(),1)

    def test_manual_provider_without_website_can_be_tracked(self):
        response = self.client.post(reverse('provider_create', args=[self.move.pk]),
            {'name': 'Neighbourhood packer', 'service_type': 'packer', 'contact_url': '', 'phone': '+91 98765 43210'})
        self.assertEqual(response.status_code, 302)
        provider = Provider.objects.get()
        self.assertEqual(provider.service_type, 'packer')
        self.assertEqual(provider.phone, '+91 98765 43210')
        self.assertContains(self.client.get(reverse('provider_booking', args=[self.move.pk, provider.pk])),
            '+91 98765 43210')

    def test_archive_restore(self):
        provider=self.manual(); url=reverse('provider_archive',args=[self.move.pk,provider.pk])
        self.client.post(url,{'action':'archive'}); self.client.post(url,{'action':'archive'})
        provider.refresh_from_db(); self.assertTrue(provider.is_archived)
        self.client.post(url,{'action':'restore'}); provider.refresh_from_db(); self.assertFalse(provider.is_archived)

    def test_cross_account_routes_and_cross_move_ids(self):
        provider=self.manual(); self.client.force_login(self.other)
        for name,args in [('provider_list',[self.move.pk]),('provider_search',[self.move.pk]),('provider_create',[self.move.pk]),
                          ('provider_edit',[self.move.pk,provider.pk]),('provider_archive',[self.move.pk,provider.pk]),
                          ('provider_live',[self.move.pk,provider.pk]),('provider_shortlist',[self.move.pk])]:
            self.assertEqual(self.client.post(reverse(name,args=args)).status_code,404)

    def test_google_shortlist_stores_ids_only_and_prevents_duplicates(self):
        url=reverse('provider_shortlist',args=[self.move.pk]); token=self.token()
        self.client.post(url,{'token':token,'name':'Do not store Google content','contact_url':'https://example.com'})
        self.client.post(url,{'token':token})
        provider=Provider.objects.get()
        self.assertEqual(provider.source,'google_places'); self.assertEqual(provider.place_id,'ChIJ_example')
        self.assertEqual(provider.name,'Example mover'); self.assertEqual(provider.contact_url,'')
        self.assertIn('query_place_id=ChIJ_example',provider.contact_link)

    def test_invalid_expired_and_wrong_move_tokens(self):
        url=reverse('provider_shortlist',args=[self.move.pk])
        for token in ['bad',self.token(move=999),self.token(owner=self.other.pk),self.token(place='../escape'),self.token(service='other')]:
            self.assertEqual(self.client.post(url,{'token':token}).status_code,400)
        with patch('django.core.signing.time.time',return_value=1):
            token=self.token()
        self.assertEqual(self.client.post(url,{'token':token}).status_code,400)
        self.assertFalse(Provider.objects.exists())

    def test_mutations_require_post_and_csrf(self):
        provider=self.manual(); csrf=Client(enforce_csrf_checks=True); csrf.force_login(self.owner)
        for name,args in [('provider_shortlist',[self.move.pk]),('provider_archive',[self.move.pk,provider.pk]),('provider_live',[self.move.pk,provider.pk])]:
            url=reverse(name,args=args)
            self.assertEqual(self.client.get(url).status_code,405)
            self.assertEqual(csrf.post(url).status_code,403)

    @override_settings(GOOGLE_PLACES_API_KEY='')
    @patch('moves.places.urlopen')
    def test_no_key_no_network_and_manual_option(self,network):
        response=self.client.post(reverse('provider_search',args=[self.move.pk]),{'service_type':'mover','location':'Pune'})
        self.assertContains(response,'not configured'); network.assert_not_called()
        self.assertContains(response,'add a provider manually')

    @patch('moves.provider_views.search_providers')
    def test_search_results_escape_names_and_issue_id_only_tokens(self,search):
        search.return_value=[{'place_id':'ChIJ_test','name':'<script>bad</script>','address':'Example area','contact_url':'https://maps.google.com',
                              'phone': '+91 99999 99999', 'website': 'https://example.com', 'attributions':[]}]
        response=self.client.post(reverse('provider_search',args=[self.move.pk]),{'service_type':'cleaner','location':'Example city'})
        self.assertContains(response,'&lt;script&gt;'); self.assertNotContains(response,'<script>bad')
        self.assertContains(response,'+91 99999 99999')
        self.assertContains(response,'https://example.com')
        self.assertIn('no-store',response.headers['Cache-Control'])
        payload=signing.loads(response.context['results'][0]['token'],salt=TOKEN_SALT)
        self.assertEqual(set(payload),{'move','owner','service','place','name'})
        self.assertFalse(Provider.objects.exists())
        search.return_value=[]
        self.assertContains(self.client.post(reverse('provider_search',args=[self.move.pk]),{'service_type':'mover','location':'None'}),'No matching providers found')

    @patch('moves.provider_views.provider_details')
    def test_live_details_are_explicit_and_not_persisted(self,details):
        provider=Provider.objects.create(move=self.move,source='google_places',place_id='ChIJ_test',service_type='mover')
        details.return_value={'name':'Live name','address':'Live address','contact_url':'https://maps.google.com','attributions':[]}
        self.client.get(reverse('provider_list',args=[self.move.pk])); details.assert_not_called()
        response=self.client.post(reverse('provider_live',args=[self.move.pk,provider.pk]),HTTP_HX_REQUEST='true')
        self.assertContains(response,'Live name'); self.assertIn('no-store',response.headers['Cache-Control'])
        provider.refresh_from_db(); self.assertEqual(provider.name,'Live name')


@override_settings(GOOGLE_PLACES_API_KEY='test-secret-not-a-real-key')
class PlacesAdapterTests(TestCase):
    def response(self,mocked,data):
        response=MagicMock(); response.read.return_value=json.dumps(data).encode()
        mocked.return_value.__enter__.return_value=response

    @patch('moves.places.urlopen')
    def test_search_supports_additional_moving_services(self, mocked):
        self.response(mocked, {'places': []})
        expected = {'transport': 'goods transport services', 'packer': 'packing services for moving',
                    'storage': 'self storage facilities', 'handyman': 'furniture assembly handyman services'}
        for service, query in expected.items():
            search_providers(service, 'Pune')
            request = mocked.call_args.args[0]
            self.assertEqual(json.loads(request.data)['textQuery'], f'{query} in Pune')
        with self.assertRaises(PlacesError):
            search_providers('other', 'Pune')

    @patch('moves.places.urlopen')
    def test_request_fields_normalization_attribution_and_closed_filter(self,mocked):
        item={'id':'ChIJ_test','displayName':{'text':'Test provider'},'formattedAddress':'Area','googleMapsUri':'https://maps.google.com',
              'internationalPhoneNumber':'+91 99999 99999','websiteUri':'https://business.example',
              'attributions':[{'provider':'Data provider','providerUri':'https://example.com'}]}
        self.response(mocked,{'places':[item,item,{**item,'id':'ChIJ_closed','businessStatus':'CLOSED_PERMANENTLY'}]})
        result=search_providers('mover','Pune')
        self.assertEqual(len(result),1); self.assertEqual(result[0]['attributions'][0]['name'],'Data provider')
        self.assertEqual(result[0]['phone'], '+91 99999 99999')
        self.assertEqual(result[0]['website'], 'https://business.example')
        self.assertEqual(result[0]['website_host'], 'business.example')
        request=mocked.call_args.args[0]; payload=json.loads(request.data)
        self.assertEqual(request.full_url,'https://places.googleapis.com/v1/places:searchText')
        self.assertEqual(payload['textQuery'],'moving companies in Pune'); self.assertEqual(payload['pageSize'],10)
        self.assertEqual(request.get_header('X-goog-api-key'),'test-secret-not-a-real-key')
        self.assertNotIn('*',request.get_header('X-goog-fieldmask'))
        self.assertNotIn('rating',request.get_header('X-goog-fieldmask'))
        self.assertIn('places.websiteUri', request.get_header('X-goog-fieldmask'))
        self.assertIn('places.internationalPhoneNumber', request.get_header('X-goog-fieldmask'))

    @patch('moves.places.urlopen')
    def test_errors_are_safe_and_empty_is_valid(self,mocked):
        for error in [HTTPError('url',403,'secret upstream message',None,None),HTTPError('url',429,'secret upstream message',None,None),URLError('private detail')]:
            mocked.side_effect=error
            with self.assertRaises(PlacesError) as captured: search_providers('cleaner','Area')
            self.assertNotIn('secret',str(captured.exception)); self.assertNotIn('private detail',str(captured.exception))
        mocked.side_effect=None; self.response(mocked,{})
        self.assertEqual(search_providers('cleaner','Area'),[])

    @patch('moves.places.urlopen')
    def test_bad_schema_bad_url_and_details_mismatch(self,mocked):
        self.response(mocked,{'places':'bad'})
        with self.assertRaises(PlacesError): search_providers('mover','Area')
        self.response(mocked,{'places':[{'id':'ChIJ_test','displayName':{'text':'Name'},'googleMapsUri':'javascript:bad'}]})
        self.assertEqual(search_providers('mover','Area')[0]['contact_url'],'')
        self.response(mocked,{'id':'ChIJ_other','displayName':{'text':'Wrong'}})
        with self.assertRaises(PlacesError): provider_details('ChIJ_test')
        with self.assertRaises(PlacesError): provider_details('../private')

    @patch('moves.places.urlopen')
    def test_contact_fields_loaded_only_for_explicit_details(self,mocked):
        self.response(mocked,{'id':'ChIJ_test','displayName':{'text':'Name'},'websiteUri':'https://example.com','nationalPhoneNumber':'12345'})
        detail=provider_details('ChIJ_test',include_contact=True)
        self.assertEqual(detail['website'],'https://example.com')
        self.assertEqual(detail['phone'],'12345')
        mask=mocked.call_args.args[0].get_header('X-goog-fieldmask')
        self.assertIn('websiteUri',mask);self.assertIn('nationalPhoneNumber',mask)
