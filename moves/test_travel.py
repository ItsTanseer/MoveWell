from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Move, TravelBooking


class TravelTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('travel-owner')
        self.other = User.objects.create_user('travel-other')
        self.move = Move.objects.create(owner=self.owner, title='India move',
            move_date=timezone.localdate()+timedelta(days=20), timezone='Asia/Kolkata',
            origin='Patna', destination='Udupi', home_size='2bed', budget=20000)
        self.client.force_login(self.owner)

    def payload(self, **changes):
        return {'mode': 'rail', 'origin': 'Patna Junction', 'destination': 'Udupi',
                'travel_date': (self.move.move_date+timedelta(days=1)).isoformat(),
                'passengers': '2', 'status': 'planned', **changes}

    def test_track_confirmed_ticket(self):
        page = self.client.get(reverse('travel_list', args=[self.move.pk]))
        self.assertContains(page, 'Find tickets')
        create = reverse('travel_create', args=[self.move.pk])
        self.assertEqual(self.client.post(create, self.payload()).status_code, 302)
        trip = TravelBooking.objects.get()
        self.assertEqual(trip.status, 'planned')
        edit = reverse('travel_edit', args=[self.move.pk, trip.pk])
        response = self.client.post(edit, self.payload(status='confirmed', booking_site='IRCTC',
            booking_reference='PNR123', departure_time='12:00',
            arrival_date=(self.move.move_date+timedelta(days=2)).isoformat(),
            arrival_time='10:00', paid_amount='2500'))
        self.assertEqual(response.status_code, 302)
        trip.refresh_from_db()
        self.assertEqual(trip.booking_reference, 'PNR123')
        self.assertEqual(trip.paid_amount, 2500)
        self.assertEqual(trip.departure_at.date(), self.move.move_date+timedelta(days=1))
        self.assertEqual(trip.arrival_at.date(), self.move.move_date+timedelta(days=2))
        self.assertContains(self.client.get(reverse('travel_list', args=[self.move.pk])), 'PNR123')

    def test_unconfirmed_ticket_and_bad_times_rejected(self):
        create = reverse('travel_create', args=[self.move.pk])
        response = self.client.post(create, self.payload(status='confirmed'))
        self.assertContains(response, 'Enter the ticket or booking reference')
        self.assertFalse(TravelBooking.objects.exists())
        response = self.client.post(create, self.payload(departure_time='12:00', arrival_time='10:00'))
        self.assertContains(response, 'Arrival must be after departure')
        self.assertFalse(TravelBooking.objects.exists())

    def test_owner_scope_and_archive(self):
        trip = TravelBooking.objects.create(move=self.move, mode='flight', origin='Patna', destination='Mangalore',
            travel_date=self.move.move_date)
        archive = reverse('travel_archive', args=[self.move.pk, trip.pk])
        self.assertEqual(self.client.get(archive).status_code, 405)
        self.assertEqual(self.client.post(archive, {'action': 'archive'}).status_code, 302)
        trip.refresh_from_db(); self.assertTrue(trip.is_archived)
        self.assertEqual(self.client.post(archive, {'action': 'restore'}).status_code, 302)
        trip.refresh_from_db(); self.assertFalse(trip.is_archived)
        self.client.force_login(self.other)
        for url in [reverse('travel_list', args=[self.move.pk]),
                    reverse('travel_create', args=[self.move.pk]),
                    reverse('travel_edit', args=[self.move.pk, trip.pk])]:
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(archive, {'action': 'archive'}).status_code, 404)
