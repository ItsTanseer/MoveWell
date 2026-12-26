import json
from datetime import datetime, time, timedelta
from unittest.mock import MagicMock, patch
from urllib.error import URLError
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .appointments import reconcile_provider
from .models import Move, Provider, ReplanDraft, Task
from .planning import apply_draft, create_draft
from .replanning import ReplanError, apply_replan, create_replan_draft, proposal


@override_settings(OLLAMA_TIMEOUT=2)
@override_settings(AI_PROVIDER='ollama')
class ReplanningTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('replan-owner')
        self.other = User.objects.create_user('replan-other')
        self.move = Move.objects.create(owner=self.owner, title='My move',
            move_date=timezone.localdate() + timedelta(days=40), timezone='Asia/Kolkata',
            origin='Private old address', destination='Private new address',
            home_size='2bed', budget=20000, needs_movers=True, needs_cleaning=True)
        full = create_draft(self.move, 'built_in')
        apply_draft(self.move.pk, full.pk, self.owner)
        self.move.refresh_from_db()
        self.client.force_login(self.owner)

    def booking_time(self, hour):
        return datetime.combine(self.move.move_date, time(hour=hour), tzinfo=ZoneInfo(self.move.timezone))

    def test_move_date_replan_is_preview_first_and_preserves_user_edits(self):
        access = self.move.tasks.get(plan_key='access')
        original_date = access.due_date
        packing = self.move.tasks.get(plan_key='packing')
        packing.is_customized = True
        packing.save(update_fields=['is_customized'])
        self.move.move_date += timedelta(days=3)
        self.move.replan_pending = True
        self.move.save(update_fields=['move_date', 'replan_pending'])
        response = self.client.post(reverse('replan_start', args=[self.move.pk]), {'engine': 'built_in'})
        self.assertEqual(response.status_code, 302)
        draft = ReplanDraft.objects.get()
        self.assertTrue(any(row['task_id'] == access.pk for row in draft.data['changes']))
        self.assertTrue(any(row['title'] == packing.title for row in draft.data['protected']))
        access.refresh_from_db()
        self.assertEqual(access.due_date, original_date)
        self.assertContains(self.client.get(response.url), 'Approve revised task dates')
        save = reverse('replan_apply', args=[self.move.pk, draft.pk])
        self.assertEqual(self.client.post(save).status_code, 302)
        access.refresh_from_db()
        packing.refresh_from_db()
        self.move.refresh_from_db()
        self.assertEqual(access.due_date, original_date + timedelta(days=3))
        self.assertFalse(self.move.replan_pending)
        self.assertFalse(packing.is_archived)
        count = self.move.tasks.count()
        self.assertEqual(self.client.post(save).status_code, 302)
        self.assertEqual(self.move.tasks.count(), count)

    def test_timing_overlap_and_budget_are_checked_without_changing_bookings(self):
        mover = Provider.objects.create(move=self.move, name='Mover', service_type='mover',
            booking_status='confirmed', booking_time=self.booking_time(12),
            booking_end_time=self.booking_time(15), agreed_price=30000)
        cleaner = Provider.objects.create(move=self.move, name='Cleaner', service_type='cleaner',
            booking_status='confirmed', booking_time=self.booking_time(14),
            booking_end_time=self.booking_time(16), agreed_price=5000)
        reconcile_provider(mover)
        reconcile_provider(cleaner)
        plan = proposal(self.move)
        self.assertTrue(any('overlaps' in text for text in plan['warnings']))
        self.assertTrue(any('Cleaning starts before' in text for text in plan['warnings']))
        self.assertTrue(any('exceed the move budget' in text for text in plan['warnings']))
        self.assertEqual(plan['budget']['committed'], '35000.00')
        draft = create_replan_draft(self.move, 'built_in')
        self.assertFalse(draft.data['blockers'])
        self.assertEqual(self.client.post(reverse('replan_apply', args=[self.move.pk, draft.pk])).status_code, 302)
        mover.refresh_from_db()
        cleaner.refresh_from_db()
        self.assertEqual(mover.booking_time, self.booking_time(12))
        self.assertEqual(cleaner.booking_time, self.booking_time(14))

    def test_impossible_dependency_blocks_apply(self):
        packing = self.move.tasks.get(plan_key='packing')
        packing.is_customized = True
        packing.due_date = self.move.move_date + timedelta(days=1)
        packing.save(update_fields=['is_customized', 'due_date'])
        draft = create_replan_draft(self.move, 'built_in')
        self.assertTrue(draft.data['blockers'])
        page = self.client.get(reverse('replan_preview', args=[self.move.pk, draft.pk]))
        self.assertContains(page, 'Resolve these task-order conflicts')
        self.assertNotContains(page, 'Approve revised task dates')
        with self.assertRaises(ReplanError):
            apply_replan(self.move.pk, draft.pk, self.owner)
        self.assertIsNone(ReplanDraft.objects.get(pk=draft.pk).applied_at)

    def test_changed_booking_or_task_makes_review_stale(self):
        self.move.move_date += timedelta(days=2)
        self.move.save(update_fields=['move_date'])
        draft = create_replan_draft(self.move, 'built_in')
        provider = Provider.objects.create(move=self.move, name='New mover', service_type='mover',
            booking_status='confirmed', booking_time=self.booking_time(12), agreed_price=1000)
        reconcile_provider(provider)
        page = self.client.get(reverse('replan_preview', args=[self.move.pk, draft.pk]))
        self.assertContains(page, 'changed after this review')
        with self.assertRaises(ReplanError):
            apply_replan(self.move.pk, draft.pk, self.owner)
        second = create_replan_draft(self.move, 'built_in')
        task = self.move.tasks.get(plan_key='inventory')
        task.notes = 'My updated list'
        task.save(update_fields=['notes'])
        with self.assertRaises(ReplanError):
            apply_replan(self.move.pk, second.pk, self.owner)

    @patch('moves.replanning.urlopen')
    def test_local_ai_explains_only_and_falls_back_if_unavailable(self, open_url):
        response = MagicMock()
        response.read.return_value = json.dumps({'done': True, 'message': {'content': json.dumps({
            'summary': 'Check the mover time with the cleaner.',
            'steps': ['Call the cleaner to confirm the new time.']})}}).encode()
        open_url.return_value.__enter__.return_value = response
        draft = create_replan_draft(self.move, 'local_ai')
        self.assertEqual(draft.engine, 'local_ai')
        self.assertIn('cleaner', draft.data['advice']['summary'])
        request = open_url.call_args.args[0]
        self.assertNotIn('Private old address', request.data.decode())
        self.assertNotIn('Private new address', request.data.decode())
        open_url.side_effect = URLError('offline')
        fallback = create_replan_draft(self.move, 'local_ai')
        self.assertEqual(fallback.engine, 'built_in')
        self.assertTrue(fallback.notice)

    def test_owner_scope_post_only_and_booking_change_prompt(self):
        provider = Provider.objects.create(move=self.move, name='Mover', service_type='mover')
        booking = reverse('provider_booking', args=[self.move.pk, provider.pk])
        self.assertEqual(self.client.post(booking, {'booking_status': 'selected',
            'booking_reference': '', 'booking_time': '', 'booking_end_time': '', 'agreed_price': ''}).status_code, 302)
        self.assertContains(self.client.get(reverse('move_detail', args=[self.move.pk])), 'Review the updated plan')
        draft = create_replan_draft(self.move, 'built_in')
        apply_url = reverse('replan_apply', args=[self.move.pk, draft.pk])
        self.assertEqual(self.client.get(apply_url).status_code, 405)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.owner)
        self.assertEqual(csrf.post(apply_url).status_code, 403)
        self.client.force_login(self.other)
        for name, args in [('replan_start', [self.move.pk]),
                           ('replan_preview', [self.move.pk, draft.pk])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 404)
        self.assertEqual(self.client.post(apply_url).status_code, 404)
