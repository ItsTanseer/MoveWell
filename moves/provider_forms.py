import re
from django import forms
from .models import Provider
from .places import safe_url


class ProviderSearchForm(forms.Form):
    service_type = forms.ChoiceField(choices=[(key, label) for key, label in Provider.SERVICES if key != 'other'])
    location = forms.CharField(max_length=160, min_length=2, label='Search near',
                               help_text='Prefilled from the current address. Change it if you want to search elsewhere.')


class ProviderForm(forms.ModelForm):
    notes = forms.CharField(required=False, max_length=3000, widget=forms.Textarea(attrs={'rows': 3}))

    class Meta:
        model = Provider
        fields = ['name', 'service_type', 'contact_url', 'phone', 'source_note', 'notes']
        labels = {'contact_url': 'Website or contact page', 'phone': 'Phone number', 'source_note': 'Where you found them'}

    def __init__(self, *args, move, **kwargs):
        super().__init__(*args, **kwargs)
        self.move = move
        self.fields['name'].required = True
        self.fields['contact_url'].required = False
        self.fields['source_note'].help_text = 'Optional: recommendation from a friend, a business card, or a directory.'
        if self.instance.source == 'google_places':
            for field in ['contact_url', 'phone', 'source_note', 'service_type']:
                self.fields.pop(field)
            self.fields['name'].required = False
            self.fields['name'].label = 'Your label'
            self.fields['name'].help_text = 'Starts with the business name returned by Google. You can rename it for your shortlist.'

    def clean_contact_url(self):
        value = self.cleaned_data['contact_url']
        if value and not safe_url(value):
            raise forms.ValidationError('Enter a valid http or https contact page without embedded credentials.')
        return value

    def clean_phone(self):
        value = self.cleaned_data['phone'].strip()
        if value and not re.fullmatch(r'[+()\d\s.\-]{5,30}', value):
            raise forms.ValidationError('Enter a phone number using digits, spaces, +, ( ), - or .')
        return value

    def clean(self):
        cleaned = super().clean()
        if self.instance.source == 'manual' and cleaned.get('name') and 'contact_url' in cleaned:
            duplicates = Provider.objects.filter(move=self.move, source='manual', name__iexact=cleaned['name'],
                          contact_url__iexact=cleaned.get('contact_url', ''), service_type=cleaned.get('service_type')).exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise forms.ValidationError('This provider is already saved for this service. Check your shortlist or archived providers.')
        return cleaned


class BookingForm(forms.ModelForm):
    booking_time = forms.DateTimeField(required=False, label='Agreed date and time',
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        input_formats=['%Y-%m-%dT%H:%M'])
    booking_end_time = forms.DateTimeField(required=False, label='End time (optional)',
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        input_formats=['%Y-%m-%dT%H:%M'])

    class Meta:
        model = Provider
        fields = ['booking_status', 'booking_reference', 'booking_time', 'booking_end_time', 'agreed_price']
        labels = {'booking_status': 'Progress', 'booking_reference': 'Confirmation or booking reference',
                  'agreed_price': 'Agreed total price'}

    def __init__(self, *args, move, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['agreed_price'].label += f' ({move.currency})'

    def clean(self):
        data = super().clean()
        if data.get('booking_status') == 'confirmed' and not (data.get('booking_reference') or data.get('booking_time')):
            raise forms.ValidationError('To record a confirmed booking, enter the agreed time or a confirmation reference.')
        if data.get('booking_end_time') and not data.get('booking_time'):
            self.add_error('booking_end_time', 'Enter the start time first.')
        if data.get('booking_end_time') and data.get('booking_time') and data['booking_end_time'] <= data['booking_time']:
            self.add_error('booking_end_time', 'End time must be after the start time.')
        return data
