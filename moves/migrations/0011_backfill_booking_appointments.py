"""Create calendar entries for bookings that were confirmed before week 10."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import migrations


def backfill(apps, schema_editor):
    Appointment = apps.get_model('moves', 'Appointment')
    Provider = apps.get_model('moves', 'Provider')
    TravelBooking = apps.get_model('moves', 'TravelBooking')
    database = schema_editor.connection.alias

    for provider in Provider.objects.using(database).select_related('move').filter(
            booking_status='confirmed', is_archived=False, booking_time__isnull=False).iterator():
        Appointment.objects.using(database).get_or_create(
            provider_id=provider.pk,
            defaults={
                'move_id': provider.move_id,
                'title': f'{provider.get_service_type_display()} with {provider.name or "provider"}'[:200],
                'starts_at': provider.booking_time,
                'ends_at': provider.booking_end_time or provider.booking_time + timedelta(hours=1),
                'confirmed': True,
                'booking_reference': provider.booking_reference,
            },
        )

    for ticket in TravelBooking.objects.using(database).select_related('move').filter(
            status='confirmed', is_archived=False).iterator():
        if ticket.departure_at:
            start = ticket.departure_at
            end = ticket.arrival_at or start + timedelta(hours=1)
            all_day = False
        else:
            start = datetime.combine(ticket.travel_date, time.min, tzinfo=ZoneInfo(ticket.move.timezone))
            end = start + timedelta(days=1)
            all_day = True
        Appointment.objects.using(database).get_or_create(
            travel_booking_id=ticket.pk,
            defaults={
                'move_id': ticket.move_id,
                'title': f'{ticket.get_mode_display()}: {ticket.origin} to {ticket.destination}'[:200],
                'starts_at': start,
                'ends_at': end,
                'all_day': all_day,
                'confirmed': True,
                'booking_reference': ticket.booking_reference,
            },
        )


class Migration(migrations.Migration):
    dependencies = [('moves', '0010_appointment_all_day_appointment_calendar_hash_and_more')]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
