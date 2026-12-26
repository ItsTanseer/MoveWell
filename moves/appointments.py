"""Keep user-owned appointments in step with recorded bookings."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from .models import Appointment


def reconcile_move_day(move):
    start = datetime.combine(move.move_date, time.min, tzinfo=ZoneInfo(move.timezone))
    appointment, _ = Appointment.objects.get_or_create(is_move_day=True, move=move,
        defaults={'title': f'Moving day: {move.title}'[:200], 'starts_at': start,
                  'ends_at': start + timedelta(days=1), 'all_day': True, 'confirmed': True})
    appointment.title = f'Moving day: {move.title}'[:200]
    appointment.starts_at = start
    appointment.ends_at = start + timedelta(days=1)
    appointment.all_day = True
    appointment.confirmed = True
    appointment.full_clean()
    appointment.save()
    return appointment


def reconcile_provider(provider):
    appointment = Appointment.objects.filter(provider=provider).first()
    active = provider.booking_status == 'confirmed' and not provider.is_archived and provider.booking_time
    if not active and not appointment:
        return None
    if not appointment:
        appointment = Appointment(move=provider.move, provider=provider)
    if active:
        appointment.title = f'{provider.get_service_type_display()} with {provider.label}'[:200]
        appointment.starts_at = provider.booking_time
        appointment.ends_at = provider.booking_end_time or provider.booking_time + timedelta(hours=1)
        appointment.booking_reference = provider.booking_reference
        appointment.all_day = False
    appointment.confirmed = bool(active)
    appointment.full_clean()
    appointment.save()
    return appointment


def reconcile_travel(trip):
    appointment = Appointment.objects.filter(travel_booking=trip).first()
    active = (trip.status == 'confirmed' and not trip.is_archived
              and trip.departure_at and trip.arrival_at)
    if not active and not appointment:
        return None
    if not appointment:
        appointment = Appointment(move=trip.move, travel_booking=trip)
    if active:
        appointment.title = f'{trip.get_mode_display()}: {trip.origin} to {trip.destination}'[:200]
        appointment.booking_reference = trip.booking_reference
        appointment.starts_at = trip.departure_at
        appointment.ends_at = trip.arrival_at
        appointment.all_day = False
    appointment.confirmed = bool(active)
    appointment.full_clean()
    appointment.save()
    return appointment
