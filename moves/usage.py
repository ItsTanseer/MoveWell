import hashlib
import time
from django.db import transaction
from .models import UsageCounter


def consume(key, limit, seconds):
    bucket = f'{hashlib.sha256(key.encode()).hexdigest()}:{int(time.time()) // seconds}'
    with transaction.atomic():
        row, _ = UsageCounter.objects.get_or_create(key=bucket)
        row = UsageCounter.objects.select_for_update().get(pk=row.pk)
        if row.count >= limit:
            raise ValueError('Usage limit reached. Please try again later.')
        row.count += 1
        row.save(update_fields=['count'])
