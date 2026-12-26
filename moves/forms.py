from django import forms
from django.utils import timezone
from .models import Move, Task
class MoveForm(forms.ModelForm):
    origin_lat=forms.DecimalField(required=False,widget=forms.HiddenInput)
    origin_lng=forms.DecimalField(required=False,widget=forms.HiddenInput)
    destination_lat=forms.DecimalField(required=False,widget=forms.HiddenInput)
    destination_lng=forms.DecimalField(required=False,widget=forms.HiddenInput)
    class Meta:
        model=Move
        fields=['title','move_date','timezone','origin','origin_lat','origin_lng','destination','destination_lat','destination_lng','home_size','budget','currency','needs_movers','needs_cleaning','needs_transport','access_notes']
        widgets={'move_date':forms.DateInput(attrs={'type':'date'}),'access_notes':forms.Textarea(attrs={'rows':3})}
        help_texts={'timezone':'IANA name: Asia/Kolkata, Europe/London, America/New_York or UTC.','access_notes':'Stairs, lift availability, parking restrictions, or large items.'}
    def clean_move_date(self):
        value=self.cleaned_data['move_date']
        if value<timezone.localdate() and (not self.instance.pk or value!=self.instance.move_date): raise forms.ValidationError('Choose today or a future moving date.')
        return value

    def clean(self):
        cleaned=super().clean()
        for prefix in ('origin','destination'):
            lat,lng=cleaned.get(prefix+'_lat'),cleaned.get(prefix+'_lng')
            if (lat is None) != (lng is None) or (lat is not None and (not -90 <= lat <= 90 or not -180 <= lng <= 180)):
                self.add_error(prefix,'Choose a valid point on the map or enter the address manually.')
            if self.instance.pk and cleaned.get(prefix) != getattr(self.instance,prefix) and not self.data.get(prefix+'_pin_selected'):
                cleaned[prefix+'_lat']=cleaned[prefix+'_lng']=None
        return cleaned


class GeneratePlanForm(forms.Form):
    engine = forms.ChoiceField(choices=[('local_ai', 'AI suggestions'), ('built_in', 'Instant checklist')])


class TaskForm(forms.ModelForm):
    notes = forms.CharField(required=False, max_length=3000, widget=forms.Textarea(attrs={'rows': 4}))
    class Meta:
        model = Task
        fields = ['title', 'due_date', 'status', 'estimated_cost', 'estimate_currency', 'notes', 'dependencies']
        widgets = {'due_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'), 'notes': forms.Textarea(attrs={'rows': 4}), 'dependencies': forms.CheckboxSelectMultiple()}

    def __init__(self, *args, move, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['dependencies'].queryset = move.tasks.filter(is_archived=False).exclude(pk=self.instance.pk)
        self.fields['dependencies'].help_text = 'Complete or archive these tasks before completing this task.'
        self.fields['estimate_currency'].initial = self.instance.estimate_currency or move.currency
        self.fields['estimated_cost'].help_text = 'Optional estimate, not a quote or payment. Count each expense on only one task. Leave unknown costs blank; use 0 for a free task.'

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('estimated_cost') is not None and not cleaned.get('estimate_currency'):
            self.add_error('estimate_currency', 'Choose the currency for this estimate.')
        dependencies = cleaned.get('dependencies', [])
        if cleaned.get('status') == 'completed' and any(task.status != 'completed' for task in dependencies):
            self.add_error('status', 'Complete or archive the prerequisite tasks first.')
        if self.instance.pk:
            visited = set()
            def reaches_self(task):
                if task.pk == self.instance.pk:
                    return True
                if task.pk in visited:
                    return False
                visited.add(task.pk)
                return any(reaches_self(parent) for parent in task.dependencies.all())
            if any(reaches_self(task) for task in dependencies):
                self.add_error('dependencies', 'Dependencies cannot form a loop.')
        return cleaned


class TaskStatusForm(forms.Form):
    status = forms.ChoiceField(choices=Task._meta.get_field('status').choices)
