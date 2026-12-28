import json
from datetime import timedelta
from unittest.mock import patch, MagicMock
from urllib.error import URLError

from django.contrib.auth.models import User
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from pydantic import ValidationError

from .models import Move, PlanDraft, Task
from .planning import Plan, PlanningError, apply_draft, create_draft, facts, local_today, refine_locally, scheduled_date, standard_plan


@override_settings(AI_PROVIDER='ollama')
class PlanningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('planner')
        cls.other = User.objects.create_user('other-planner')
        cls.move = Move.objects.create(owner=cls.owner, title='My move', move_date=timezone.localdate()+timedelta(days=40),
            timezone='UTC', origin='First home', destination='Second home', home_size='2bed', budget=20000,
            needs_movers=True, needs_cleaning=True, needs_transport=True)

    def setUp(self):
        self.client.force_login(self.owner)

    def draft(self):
        return create_draft(self.move, 'built_in')

    def saved_plan(self):
        draft = self.draft()
        apply_draft(self.move.pk, draft.pk, self.owner)
        self.move.refresh_from_db()
        return draft

    def test_service_selection_and_dependencies(self):
        keys = {task.key for task in standard_plan(self.move).tasks}
        self.assertTrue({'mover_quotes', 'mover_confirm', 'transport', 'cleaning'} <= keys)
        self.move.needs_movers = self.move.needs_cleaning = self.move.needs_transport = False
        keys = {task.key for task in standard_plan(self.move).tasks}
        self.assertTrue('helpers' in keys)
        self.assertFalse({'mover_quotes', 'mover_confirm', 'transport', 'cleaning'} & keys)

    def test_short_notice_and_timezone_dates(self):
        self.move.move_date = local_today(self.move)
        plan = standard_plan(self.move)
        self.assertTrue(all(scheduled_date(self.move, t.offset) >= local_today(self.move) for t in plan.tasks))
        fixed = timezone.datetime(2026, 1, 1, 23, 30, tzinfo=timezone.get_current_timezone())
        self.move.timezone = 'Asia/Kolkata'
        with patch('moves.planning.timezone.now', return_value=fixed):
            self.assertEqual(str(local_today(self.move)), '2026-01-02')

    def test_historical_move_does_not_generate(self):
        self.move.move_date = local_today(self.move) - timedelta(days=1)
        with self.assertRaises(PlanningError):
            self.draft()

    def test_preview_becomes_stale_when_local_day_changes(self):
        draft = self.draft()
        tomorrow = local_today(self.move) + timedelta(days=1)
        with patch('moves.planning.local_today', return_value=tomorrow):
            with self.assertRaises(PlanningError):
                apply_draft(self.move.pk, draft.pk, self.owner)
        self.assertFalse(Task.objects.exists())

    def test_budget_snapshot_matches_before_and_after_database_reload(self):
        before = facts(self.move)
        self.move.refresh_from_db()
        self.assertEqual(before, facts(self.move))

    def test_task_notes_have_a_server_side_length_limit(self):
        response = self.client.post(reverse('task_create', args=[self.move.pk]),
                                    {'title': 'Long notes', 'status': 'planned', 'notes': 'x' * 3001})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Task.objects.filter(title='Long notes').exists())

    @patch('moves.planning.refine_locally', side_effect=lambda move, plan: plan)
    def test_preview_does_not_create_tasks_and_save_is_idempotent(self, refine):
        page = self.client.get(reverse('plan_generate', args=[self.move.pk]))
        self.assertNotContains(page, '<select')
        response = self.client.post(reverse('plan_generate', args=[self.move.pk]), {})
        self.assertEqual(response.status_code, 302)
        refine.assert_called_once()
        self.assertFalse(Task.objects.exists())
        draft = PlanDraft.objects.get()
        self.assertContains(self.client.get(response.url), 'Save this plan')
        url = reverse('plan_save', args=[self.move.pk, draft.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        count = Task.objects.count()
        self.client.post(url)
        self.assertEqual(Task.objects.count(), count)
        self.assertEqual(self.move.tasks.get(plan_key='packing').dependencies.get().plan_key, 'supplies')

    def test_regeneration_preserves_progress_custom_and_archived(self):
        self.saved_plan()
        task = self.move.tasks.get(plan_key='inventory')
        task.status = 'completed'; task.notes = 'My existing inventory'; task.save()
        edited = self.move.tasks.get(plan_key='packing')
        edited.is_customized = True; edited.title = 'My packing'; edited.save()
        archived = self.move.tasks.get(plan_key='cleaning')
        archived.is_archived = True; archived.save()
        manual = Task.objects.create(move=self.move, title='Collect spare key')
        count = self.move.tasks.count()
        self.move.move_date += timedelta(days=10); self.move.save()
        draft = self.draft(); apply_draft(self.move.pk, draft.pk, self.owner)
        task.refresh_from_db(); edited.refresh_from_db(); archived.refresh_from_db()
        self.assertEqual(task.status, 'completed'); self.assertEqual(task.notes, 'My existing inventory')
        self.assertEqual(edited.title, 'My packing'); self.assertTrue(archived.is_archived)
        self.assertTrue(Task.objects.filter(pk=manual.pk).exists())
        self.assertEqual(self.move.tasks.count(), count)
        self.assertEqual(self.move.tasks.get(plan_key='access').due_date, self.move.move_date-timedelta(days=21))

    def test_changed_move_stale_preview_and_expiration(self):
        draft = self.draft()
        self.move.budget = 123; self.move.save()
        with self.assertRaises(PlanningError): apply_draft(self.move.pk, draft.pk, self.owner)
        self.assertFalse(Task.objects.exists())
        draft = self.draft()
        PlanDraft.objects.filter(pk=draft.pk).update(created_at=timezone.now()-timedelta(days=2))
        with self.assertRaises(PlanningError): apply_draft(self.move.pk, draft.pk, self.owner)

    def test_old_preview_cannot_overwrite_new_plan(self):
        old = self.draft(); newer = self.draft()
        apply_draft(self.move.pk, newer.pk, self.owner)
        with self.assertRaises(PlanningError): apply_draft(self.move.pk, old.pk, self.owner)

    def test_cross_account_all_routes_are_private(self):
        draft = self.saved_plan(); task = self.move.tasks.first()
        self.client.force_login(self.other)
        for name,args in [('plan_generate',[self.move.pk]), ('plan_preview',[self.move.pk,draft.pk]),
                          ('plan_save',[self.move.pk,draft.pk]), ('task_create',[self.move.pk]),
                          ('task_edit',[self.move.pk,task.pk]), ('task_status',[self.move.pk,task.pk]),
                          ('task_archive',[self.move.pk,task.pk])]:
            with self.subTest(route=name):
                self.assertEqual(self.client.post(reverse(name,args=args), {'status':'completed','action':'archive'}).status_code, 404)

    def test_post_only_and_csrf_protection(self):
        draft = self.saved_plan(); task = self.move.tasks.first()
        csrf = Client(enforce_csrf_checks=True); csrf.force_login(self.owner)
        for name,args in [('plan_save',[self.move.pk,draft.pk]), ('task_status',[self.move.pk,task.pk]), ('task_archive',[self.move.pk,task.pk])]:
            url = reverse(name,args=args)
            self.assertEqual(self.client.get(url).status_code,405)
            self.assertEqual(csrf.post(url).status_code,403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('plan_generate',args=[self.move.pk])).status_code,302)

    def test_blocked_completion_and_htmx_response(self):
        self.saved_plan()
        task = self.move.tasks.get(plan_key='supplies')
        url = reverse('task_status',args=[self.move.pk,task.pk])
        response = self.client.post(url,{'status':'completed'},HTTP_HX_REQUEST='true')
        self.assertContains(response,'prerequisite tasks first')
        task.refresh_from_db(); self.assertEqual(task.status,'planned')
        task.dependencies.update(status='completed')
        response = self.client.post(url,{'status':'completed'},HTTP_HX_REQUEST='true')
        self.assertContains(response,'id="task-board"'); self.assertNotContains(response,'<!doctype')
        task.refresh_from_db(); self.assertEqual(task.status,'completed')

    def test_archive_and_restore_are_explicit_idempotent_actions(self):
        task = Task.objects.create(move=self.move,title='Extra')
        url = reverse('task_archive',args=[self.move.pk,task.pk])
        self.client.post(url,{'action':'archive'}); self.client.post(url,{'action':'archive'})
        task.refresh_from_db(); self.assertTrue(task.is_archived)
        self.client.post(url,{'action':'restore'}); task.refresh_from_db(); self.assertFalse(task.is_archived)

    def test_custom_tasks_editing_cycles_and_foreign_dependencies(self):
        a = Task.objects.create(move=self.move,title='A')
        b = Task.objects.create(move=self.move,title='B'); b.dependencies.add(a)
        payload = {'title':'A','status':'planned','dependencies':[b.pk],'notes':'Test'}
        response = self.client.post(reverse('task_edit',args=[self.move.pk,a.pk]),payload)
        self.assertContains(response,'cannot form a loop')
        other_move = Move.objects.create(owner=self.other,title='Other',move_date=self.move.move_date,origin='X',destination='Y',home_size='studio',budget=0)
        foreign = Task.objects.create(move=other_move,title='Private')
        payload['dependencies']=[foreign.pk]
        response=self.client.post(reverse('task_edit',args=[self.move.pk,a.pk]),payload)
        self.assertEqual(response.status_code,200); self.assertFalse(a.dependencies.exists())
        payload['dependencies']=[]; payload['title']='My task'
        self.assertEqual(self.client.post(reverse('task_create',args=[self.move.pk]),payload).status_code,302)
        self.assertTrue(Task.objects.get(title='My task').is_customized)

    def test_invalid_status_and_escaped_notes(self):
        task = Task.objects.create(move=self.move,title='Extra',notes='<script>alert(1)</script>')
        self.client.post(reverse('task_status',args=[self.move.pk,task.pk]),{'status':'hacked'})
        task.refresh_from_db(); self.assertEqual(task.status,'planned')
        response=self.client.get(reverse('move_detail',args=[self.move.pk]))
        self.assertContains(response,'&lt;script&gt;'); self.assertNotContains(response,'<script>alert')

    def test_graph_schema_rejects_duplicates_unknowns_cycles_and_bad_dates(self):
        base=standard_plan(self.move).model_dump()
        for change in ['duplicate','unknown','cycle','late']:
            data=json.loads(json.dumps(base))
            if change=='duplicate': data['tasks'].append(data['tasks'][0])
            if change=='unknown': data['tasks'][0]['dependencies']=['missing']
            if change=='cycle': data['tasks'][0]['dependencies']=['inventory']
            if change=='late': data['tasks'][0]['dependencies']=['settle']
            with self.subTest(change=change), self.assertRaises(ValidationError): Plan.model_validate(data)

    @patch('moves.planning.urlopen',side_effect=URLError('unavailable'))
    def test_ai_failure_is_labelled_fallback(self, mocked):
        draft=create_draft(self.move,'local_ai')
        self.assertEqual(draft.engine,'built_in'); self.assertTrue(draft.notice)
        self.assertFalse(Task.objects.exists())
        response=self.client.post(reverse('plan_generate',args=[self.move.pk]),{})
        self.assertEqual(response.status_code,302)
        self.assertContains(self.client.get(response.url),'Built-in checklist')

    @patch('moves.planning.urlopen')
    def test_notes_create_grounded_tasks_with_dependencies(self, mocked):
        self.move.access_notes = 'Building requires a reserved loading slot.'
        extra = {'title': 'Reserve the loading slot', 'notes': 'Contact building management and agree a loading time.',
                 'source_quote': 'reserved loading slot', 'placement': 'access -> move_day'}
        response = MagicMock()
        def respond(item):
            response.read.return_value = json.dumps({'done': True, 'message': {'content': json.dumps({
                'summary': 'Plan with building access arrangements', 'tips': [], 'additional_tasks': [item]})}}).encode()
        respond(extra)
        mocked.return_value.__enter__.return_value = response
        plan = refine_locally(self.move, standard_plan(self.move))
        added = next(t for t in plan.tasks if t.key.startswith('personal_'))
        self.assertIn(added.key, next(t for t in plan.tasks if t.key == 'move_day').dependencies)
        self.assertEqual(added.dependencies, ['access'])
        self.assertIn('reserved loading slot', added.notes)
        respond({**extra, 'source_quote': 'an invented requirement'})
        with self.assertRaises(PlanningError): refine_locally(self.move, standard_plan(self.move))
        respond({**extra, 'placement': 'move_day -> access'})
        with self.assertRaises(PlanningError): refine_locally(self.move, standard_plan(self.move))

    def test_home_size_changes_packing_schedule(self):
        self.move.home_size = '1bed'
        small = {t.key: t for t in standard_plan(self.move).tasks}
        self.move.home_size = '4plus'
        large = {t.key: t for t in standard_plan(self.move).tasks}
        self.assertLess(large['packing'].offset, small['packing'].offset)
        self.assertLessEqual(large['supplies'].offset, large['packing'].offset)

    @patch('moves.planning.urlopen')
    def test_local_ai_validates_structured_response_and_excludes_addresses(self,mocked):
        response=MagicMock()
        response.read.return_value=json.dumps({'done':True,'message':{'content':json.dumps({'summary':'Plan for stairs','tips':[{'key':'access','advice':'Measure stair width before moving your desk.'}]})}}).encode()
        mocked.return_value.__enter__.return_value=response
        plan=refine_locally(self.move,standard_plan(self.move))
        self.assertIn('Local AI suggestion:',next(t.notes for t in plan.tasks if t.key=='access'))
        request=mocked.call_args.args[0]
        self.assertEqual(request.full_url,'http://127.0.0.1:11434/api/chat')
        self.assertNotIn('First home',request.data.decode())
        response.read.return_value=b'{"done": true, "message": {"content": "not json"}}'
        with self.assertRaises(PlanningError): refine_locally(self.move,standard_plan(self.move))
