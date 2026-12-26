"""Give existing moves a moving-day event and retire untimed ticket events."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import migrations


def backfill(apps, schema_editor):
    Move = apps.get_model('moves', 'Move')
    Appointment = apps.get_model('moves', 'Appointment')
    alias = schema_editor.connection.alias
    for move in Move.objects.using(alias).all().iterator():
        start = datetime.combine(move.move_date, time.min, tzinfo=ZoneInfo(move.timezone))
        Appointment.objects.using(alias).get_or_create(move_id=move.pk, is_move_day=True,
            defaults={'title': f'Moving day: {move.title}'[:200], 'starts_at': start,
                      'ends_at': start + timedelta(days=1), 'all_day': True, 'confirmed': True})
    for appointment in Appointment.objects.using(alias).select_related('travel_booking').filter(
            travel_booking__isnull=False, confirmed=True).iterator():
        trip = appointment.travel_booking
        if not trip.departure_at or not trip.arrival_at:
            appointment.confirmed = False
            appointment.save(update_fields=['confirmed'])


class Migration(migrations.Migration):
    dependencies = [('moves', '0012_appointment_is_move_day_and_more')]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
