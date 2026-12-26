from urllib.parse import quote
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import Move, Provider, QuoteReply, QuoteRequest


def request_text(move, provider):
    date=f'{move.move_date:%d %B %Y}'
    greeting=f'Hello {provider.label},\n\n'
    if provider.service_type=='cleaner':
        subject=f'Cleaning quote request near {move.origin} — {date}'
        body=(greeting+f'I am moving out of a {move.get_home_size_display()} home at {move.origin} on {date}. '
              'Please tell me your price for cleaning my old home after my belongings have been moved out.\n\n'
              'Please tell me your availability near the move date, what rooms and tasks are included, '
              'whether supplies and equipment are included, how long the clean takes, and your total price '
              'including any extra charges. Please include payment and cancellation terms.\n')
    elif provider.service_type=='transport':
        subject=f'Vehicle transport quote — {date}'
        body=(greeting+f'I need transport for belongings on {date}, from {move.origin} to {move.destination}. '
              f'The home size is {move.get_home_size_display()}.\n\n'
              'Please confirm a suitable vehicle, loading help, pickup time, delivery window, insurance, '
              'total price and any distance, waiting or extra-item charges. Please include payment and cancellation terms.\n')
    elif provider.service_type=='mover':
        subject=f'Moving service quote — {date}'
        body=(greeting+f'I am planning a move on {date} from {move.origin} to {move.destination}. '
              f'The home size is {move.get_home_size_display()}.\n\n'
              'Please quote for loading, transport and unloading, and say whether packing materials, '
              'packing help, furniture handling and insurance are included. Please confirm availability, '
              'the expected pickup/delivery window, total price, extra charges, payment and cancellation terms.\n')
    else:
        subject=f'Service quote request for my move — {date}'
        body=(greeting+f'I am moving on {date} from {move.origin} to {move.destination}. '
              f'The home size is {move.get_home_size_display()}. Please let me know which services you can provide, '
              'your availability, an itemized price, possible extra charges, and payment and cancellation terms.\n')
    if move.access_notes.strip(): body+='\nAccess and special requirements: '+move.access_notes.strip()+'\n'
    body+='\nThank you.'
    return subject,body


class RequestForm(forms.ModelForm):
    class Meta:
        model=QuoteRequest
        fields=['recipient_email','subject','body']
        widgets={'body':forms.Textarea(attrs={'rows':16})}
    def clean_body(self):
        value=self.cleaned_data['body'].strip()
        if not value: raise forms.ValidationError('Enter a request message.')
        return value


@login_required
def request_list(request,pk):
    move=get_object_or_404(Move,pk=pk,owner=request.user)
    return render(request,'moves/request_list.html',{'move':move,'requests':move.quote_requests.select_related('provider')})


@login_required
def request_edit(request,pk,provider_id,request_id=None):
    move=get_object_or_404(Move,pk=pk,owner=request.user)
    provider=get_object_or_404(Provider,pk=provider_id,move=move)
    instance=get_object_or_404(QuoteRequest,pk=request_id,move=move,provider=provider) if request_id else QuoteRequest(move=move,provider=provider)
    subject,body=request_text(move,provider)
    refresh=request.GET.get('rewrite')=='1' and request_id and not instance.sent_at
    form=RequestForm(request.POST if request.method=='POST' else None,instance=instance,
                     initial={'subject':subject,'body':body} if not request_id or refresh else {})
    if request.method=='POST' and form.is_valid():
        form.save()
        messages.success(request,'Draft saved. Nothing has been sent.')
        return redirect('request_list',pk=pk)
    return render(request,'moves/request_form.html',{'move':move,'provider':provider,'form':form,'refresh':refresh})


@login_required
@require_POST
def request_sent(request,pk,request_id):
    item=get_object_or_404(QuoteRequest,pk=request_id,move_id=pk,move__owner=request.user)
    if request.POST.get('action')=='sent' and not item.sent_at:
        item.sent_at=timezone.now(); item.save(update_fields=['sent_at'])
    elif request.POST.get('action')=='undo':
        item.sent_at=None; item.save(update_fields=['sent_at'])
    else:
        if request.POST.get('action') not in ('sent','undo'): raise Http404()
    return redirect('request_list',pk=pk)


class ReplyForm(forms.ModelForm):
    class Meta:
        model=QuoteReply
        fields=['provider','request','kind','file','pasted_text']
        widgets={'pasted_text':forms.Textarea(attrs={'rows':12})}
    def __init__(self,*args,move,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['provider'].queryset=move.providers.all()
        self.fields['request'].queryset=move.quote_requests.all()
        self.fields['request'].required=False
    def clean(self):
        data=super().clean(); kind=data.get('kind'); upload=data.get('file')
        if kind in ('pdf', 'image') and not getattr(settings, 'PRIVATE_UPLOADS_ENABLED', True):
            self.add_error('kind', 'File uploads are unavailable here. Choose pasted text instead.')
        if kind=='text':
            if not data.get('pasted_text','').strip(): self.add_error('pasted_text','Paste the provider reply.')
            if upload: self.add_error('file','Pasted text does not need a file.')
        elif kind in ('pdf','image'):
            if not upload: self.add_error('file','Choose a file.')
            elif upload.size>10*1024*1024: self.add_error('file','Maximum size is 10 MB.')
            elif kind=='pdf' and (not upload.name.lower().endswith('.pdf') or upload.read(5)!=b'%PDF-'):
                self.add_error('file','Choose a valid PDF.'); upload.seek(0)
            elif kind=='image':
                header=upload.read(12);upload.seek(0)
                if not (header.startswith(b'\x89PNG\r\n\x1a\n') or header.startswith(b'\xff\xd8\xff') or header[:4]==b'RIFF' and header[8:12]==b'WEBP'):
                    self.add_error('file','Choose a PNG, JPEG or WebP image.')
        parent=data.get('request');provider=data.get('provider')
        if parent and provider and parent.provider_id!=provider.pk:self.add_error('request','This request belongs to another provider.')
        return data


@login_required
def reply_list(request,pk):
    move=get_object_or_404(Move,pk=pk,owner=request.user)
    return render(request,'moves/reply_list.html',{'move':move,'replies':move.quote_replies.select_related('provider','request')})


@login_required
def reply_add(request,pk):
    move=get_object_or_404(Move,pk=pk,owner=request.user)
    form=ReplyForm(request.POST if request.method=='POST' else None,request.FILES if request.method=='POST' else None,move=move)
    if request.method=='POST' and form.is_valid():
        item=form.save(commit=False);item.move=move
        if item.kind=='text': item.extracted_text=item.pasted_text.strip()
        elif item.kind=='pdf':
            import pymupdf
            try:
                raw=form.cleaned_data['file'].read();form.cleaned_data['file'].seek(0)
                with pymupdf.open(stream=raw,filetype='pdf') as doc:
                    if len(doc)>50: raise ValueError('PDF exceeds 50 pages.')
                    item.extracted_text='\n'.join(page.get_text() for page in doc)[:100000]
                if not item.extracted_text.strip(): item.extraction_note='No selectable text found. A scanned PDF needs later OCR or manual pasted text.'
            except (ValueError,RuntimeError) as exc:
                form.add_error('file','PDF cannot be read or exceeds 50 pages.')
        elif item.kind=='image': item.extraction_note='Image stored privately. OCR is not included yet; paste any important text separately.'
        if form.is_valid():
            item.original_name=form.cleaned_data['file'].name[:255] if item.kind!='text' else ''
            item.save();messages.success(request,'Provider reply saved privately.')
            return redirect('reply_list',pk=pk)
    return render(request,'moves/reply_form.html',{'move':move,'form':form})


@login_required
def reply_file(request,pk,reply_id):
    item=get_object_or_404(QuoteReply,pk=reply_id,move_id=pk,move__owner=request.user)
    if not item.file: raise Http404()
    try:
        response=FileResponse(item.file.open('rb'),as_attachment=True,filename=item.original_name)
    except FileNotFoundError:
        raise Http404('The original file is unavailable.')
    response['Cache-Control']='private, no-store'
    return response
