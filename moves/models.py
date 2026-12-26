from django.conf import settings
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError
from django.db import models
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
class UsageCounter(models.Model):
    key = models.CharField(max_length=100, unique=True)
    count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

def valid_timezone(value):
    try: ZoneInfo(value)
    except (ZoneInfoNotFoundError,ValueError): raise ValidationError('Choose a valid IANA time zone, such as Asia/Kolkata.')
class Move(models.Model):
    owner=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='moves')
    title=models.CharField(max_length=120)
    move_date=models.DateField()
    timezone=models.CharField(max_length=64,default='UTC',validators=[valid_timezone])
    origin=models.CharField('Current address',max_length=300)
    destination=models.CharField('New address',max_length=300)
    origin_lat=models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)
    origin_lng=models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)
    destination_lat=models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)
    destination_lng=models.DecimalField(max_digits=9,decimal_places=6,null=True,blank=True)
    home_size=models.CharField(max_length=20,choices=[('studio','Studio'),('1bed','1 bedroom'),('2bed','2 bedrooms'),('3bed','3 bedrooms'),('4plus','4+ bedrooms')])
    budget=models.DecimalField(max_digits=12,decimal_places=2,validators=[MinValueValidator(0)])
    currency=models.CharField(max_length=3,choices=[('INR','INR'),('USD','USD'),('GBP','GBP'),('EUR','EUR'),('CAD','CAD'),('AUD','AUD')],default='INR')
    needs_movers=models.BooleanField(default=True)
    needs_cleaning=models.BooleanField(default=False)
    needs_transport=models.BooleanField(default=False)
    access_notes=models.TextField(blank=True,max_length=3000)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    plan_snapshot=models.JSONField(null=True,blank=True)
    plan_generated_at=models.DateTimeField(null=True,blank=True)
    plan_version=models.PositiveIntegerField(default=0)
    replan_pending=models.BooleanField(default=False)
    class Meta: ordering=['move_date','pk']
    def __str__(self): return self.title
    def clean(self):
        if self.origin.strip().casefold()==self.destination.strip().casefold(): raise ValidationError({'destination':'The new address must differ from the current address.'})
class Task(models.Model):
    move=models.ForeignKey(Move,on_delete=models.CASCADE,related_name='tasks')
    title=models.CharField(max_length=200)
    due_date=models.DateField(null=True,blank=True)
    status=models.CharField(max_length=20,default='planned',choices=[(s,s.replace('_',' ').title()) for s in ['planned','waiting','quoted','selected','confirmed','completed']])
    notes=models.TextField(blank=True)
    estimated_cost=models.DecimalField(max_digits=12,decimal_places=2,null=True,blank=True,validators=[MinValueValidator(0)])
    estimate_currency=models.CharField(max_length=3,blank=True,choices=Move._meta.get_field('currency').choices)
    plan_key=models.CharField(max_length=60,null=True,blank=True)
    is_customized=models.BooleanField(default=False)
    is_archived=models.BooleanField(default=False)
    dependencies=models.ManyToManyField('self',symmetrical=False,blank=True,related_name='dependents')
    class Meta:
        ordering=['due_date','pk']
        constraints=[models.UniqueConstraint(fields=['move','plan_key'],name='unique_move_plan_key')]
    def __str__(self): return self.title

class PlanDraft(models.Model):
    move=models.ForeignKey(Move,on_delete=models.CASCADE,related_name='plan_drafts')
    snapshot=models.JSONField()
    data=models.JSONField()
    engine=models.CharField(max_length=30)
    notice=models.TextField(blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    applied_at=models.DateTimeField(null=True,blank=True)


class ReplanDraft(models.Model):
    move=models.ForeignKey(Move,on_delete=models.CASCADE,related_name='replan_drafts')
    snapshot=models.JSONField()
    data=models.JSONField()
    engine=models.CharField(max_length=30)
    notice=models.TextField(blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    applied_at=models.DateTimeField(null=True,blank=True)


class Provider(models.Model):
    SERVICES = [('mover', 'Mover'), ('cleaner', 'Cleaner'), ('transport', 'Transport'),
                ('packer', 'Packing help'), ('storage', 'Storage'), ('handyman', 'Furniture assembly / handyman'),
                ('other', 'Other')]
    move = models.ForeignKey(Move, on_delete=models.CASCADE, related_name='providers')
    name = models.CharField(max_length=200, blank=True)
    contact_url = models.URLField(max_length=1000, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    service_type = models.CharField(max_length=20, choices=SERVICES)
    source = models.CharField(max_length=20, choices=[('manual', 'Added manually'), ('google_places', 'Google Maps')], default='manual')
    source_note = models.CharField(max_length=200, blank=True)
    place_id = models.CharField(max_length=255, null=True, blank=True)
    notes = models.TextField(blank=True, max_length=3000)
    is_archived = models.BooleanField(default=False)
    booking_status = models.CharField(max_length=15, choices=[('considering', 'Considering'), ('contacted', 'Contacted'),
                                                            ('selected', 'Selected'), ('confirmed', 'Confirmed')], default='considering')
    booking_reference = models.CharField(max_length=200, blank=True)
    booking_time = models.DateTimeField(null=True, blank=True)
    booking_end_time = models.DateTimeField(null=True, blank=True)
    agreed_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'pk']
        constraints = [models.UniqueConstraint(fields=['move', 'place_id', 'service_type'], name='unique_move_provider_place_service')]

    @property
    def label(self):
        return self.name or f'{self.get_service_type_display()} option {self.pk}'

    @property
    def contact_link(self):
        if self.source == 'google_places' and self.place_id:
            from urllib.parse import urlencode
            return 'https://www.google.com/maps/search/?' + urlencode({'api': '1', 'query': self.place_id, 'query_place_id': self.place_id})
        return self.contact_url

    def __str__(self):
        return self.label

class Appointment(models.Model):
    move=models.ForeignKey(Move,on_delete=models.CASCADE,related_name='appointments')
    is_move_day=models.BooleanField(default=False)
    provider=models.OneToOneField(Provider,on_delete=models.CASCADE,null=True,blank=True,related_name='appointment')
    travel_booking=models.OneToOneField('TravelBooking',on_delete=models.CASCADE,null=True,blank=True,related_name='appointment')
    title=models.CharField(max_length=200)
    starts_at=models.DateTimeField()
    ends_at=models.DateTimeField()
    all_day=models.BooleanField(default=False)
    confirmed=models.BooleanField(default=False)
    booking_reference=models.CharField(max_length=200,blank=True)
    external_event_id=models.CharField(max_length=250,blank=True)
    calendar_hash=models.CharField(max_length=64,blank=True)
    sync_error=models.CharField(max_length=300,blank=True)
    last_synced_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(ends_at__gt=models.F('starts_at')),name='appointment_positive_duration'),
                     models.UniqueConstraint(fields=['move'],condition=models.Q(is_move_day=True),name='one_move_day_appointment')]
    def clean(self):
        if self.starts_at and self.ends_at and self.ends_at<=self.starts_at: raise ValidationError('Appointment end must be after its start.')
        if self.provider_id and self.travel_booking_id:
            raise ValidationError('An appointment can be linked to a provider or a ticket, not both.')
        if self.is_move_day and (self.provider_id or self.travel_booking_id):
            raise ValidationError('Moving day cannot also be a provider or ticket appointment.')
        if self.provider_id and self.move_id and self.provider.move_id != self.move_id:
            raise ValidationError('The provider must belong to this move.')
        if self.travel_booking_id and self.move_id and self.travel_booking.move_id != self.move_id:
            raise ValidationError('The ticket must belong to this move.')
    def __str__(self): return self.title


class CalendarConnection(models.Model):
    owner=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='calendar_connection')
    encrypted_refresh_token=models.TextField()
    connected_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)


class TravelBooking(models.Model):
    MODES = [('rail', 'Train'), ('flight', 'Flight')]
    STATUSES = [('planned', 'Planning'), ('confirmed', 'Ticket confirmed')]
    move = models.ForeignKey(Move, on_delete=models.CASCADE, related_name='travel_bookings')
    mode = models.CharField(max_length=10, choices=MODES)
    origin = models.CharField(max_length=160)
    destination = models.CharField(max_length=160)
    travel_date = models.DateField()
    passengers = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    status = models.CharField(max_length=12, choices=STATUSES, default='planned')
    booking_site = models.CharField(max_length=120, blank=True)
    booking_reference = models.CharField(max_length=120, blank=True)
    departure_at = models.DateTimeField(null=True, blank=True)
    arrival_at = models.DateTimeField(null=True, blank=True)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                      validators=[MinValueValidator(0)])
    notes = models.TextField(blank=True, max_length=2000)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ['travel_date', 'pk']

    def clean(self):
        errors = {}
        if self.origin and self.destination and self.origin.strip().casefold() == self.destination.strip().casefold():
            errors['destination'] = 'Choose a different destination.'
        if self.status == 'confirmed' and not self.booking_reference.strip():
            errors['booking_reference'] = 'Enter the ticket or booking reference after purchase.'
        if self.departure_at and self.arrival_at and self.arrival_at <= self.departure_at:
            errors['arrival_at'] = 'Arrival must be after departure.'
        if errors:
            raise ValidationError(errors)


class QuoteRequest(models.Model):
    move=models.ForeignKey(Move,on_delete=models.CASCADE,related_name='quote_requests')
    provider=models.ForeignKey(Provider,on_delete=models.CASCADE,related_name='quote_requests')
    subject=models.CharField(max_length=250)
    body=models.TextField()
    recipient_email=models.EmailField(blank=True)
    sent_at=models.DateTimeField(null=True,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta: ordering=['-created_at']


class QuoteReply(models.Model):
    TYPES=[('pdf','PDF'),('image','Image'),('text','Pasted email text')]
    move=models.ForeignKey(Move,on_delete=models.CASCADE,related_name='quote_replies')
    provider=models.ForeignKey(Provider,on_delete=models.CASCADE,related_name='quote_replies')
    request=models.ForeignKey(QuoteRequest,on_delete=models.SET_NULL,null=True,blank=True,related_name='replies')
    kind=models.CharField(max_length=10,choices=TYPES)
    original_name=models.CharField(max_length=255,blank=True)
    file=models.FileField(upload_to='private_quotes/',blank=True)
    pasted_text=models.TextField(blank=True)
    extracted_text=models.TextField(blank=True)
    extraction_note=models.CharField(max_length=500,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta: ordering=['-created_at']


