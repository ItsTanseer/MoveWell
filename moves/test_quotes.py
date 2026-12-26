from datetime import timedelta
from io import BytesIO
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from .models import Move, Provider, QuoteReply, QuoteRequest


class QuoteFlowTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user('quote-owner')
        self.other=User.objects.create_user('quote-other')
        self.move=Move.objects.create(owner=self.user,title='Move',move_date=timezone.localdate()+timedelta(days=30),timezone='UTC',origin='Old Street',destination='New Street',home_size='2bed',budget=2000,needs_movers=True,access_notes='Third floor, no lift')
        self.provider=Provider.objects.create(move=self.move,name='Sample mover',service_type='mover',contact_url='https://example.com')
        self.client.force_login(self.user)

    def test_request_contains_same_move_facts_and_sent_is_manual(self):
        url=reverse('request_create',args=[self.move.pk,self.provider.pk])
        page=self.client.get(url)
        for value in ['Old Street','New Street','Third floor','2 bedrooms','loading, transport and unloading']:
            self.assertContains(page,value)
        response=self.client.post(url,{'subject':'Quote','body':'Please quote this move','recipient_email':'provider@example.com'})
        self.assertEqual(response.status_code,302)
        item=QuoteRequest.objects.get();self.assertIsNone(item.sent_at)
        self.client.post(reverse('request_sent',args=[self.move.pk,item.pk]),{'action':'sent'})
        item.refresh_from_db();self.assertIsNotNone(item.sent_at)

    def test_service_specific_requests_and_rewrite_old_draft(self):
        from .quotes import request_text
        cleaner=Provider.objects.create(move=self.move,name='Cleaning Co',service_type='cleaner')
        mover_subject,mover_body=request_text(self.move,self.provider)
        cleaning_subject,cleaning_body=request_text(self.move,cleaner)
        self.assertIn('loading, transport and unloading',mover_body)
        self.assertIn('Please tell me your price for cleaning my old home',cleaning_body)
        self.assertNotIn('loading, transport and unloading',cleaning_body)
        self.assertNotIn('Please ask me to confirm',cleaning_body)
        self.assertNotEqual(mover_subject,cleaning_subject)
        old=QuoteRequest.objects.create(move=self.move,provider=cleaner,subject='Old generic',body='Old generic body')
        response=self.client.get(reverse('request_edit',args=[self.move.pk,cleaner.pk,old.pk])+'?rewrite=1')
        self.assertContains(response,'Please tell me your price for cleaning my old home')
        old.refresh_from_db();self.assertEqual(old.body,'Old generic body')

    def test_pasted_reply_and_cross_account_privacy(self):
        response=self.client.post(reverse('reply_add',args=[self.move.pk]),{'provider':self.provider.pk,'kind':'text','pasted_text':'Price 1200 INR'})
        self.assertEqual(response.status_code,302)
        reply=QuoteReply.objects.get();self.assertEqual(reply.extracted_text,'Price 1200 INR')
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('reply_list',args=[self.move.pk])).status_code,404)
        self.assertEqual(self.client.get(reverse('reply_file',args=[self.move.pk,reply.pk])).status_code,404)
        self.assertEqual(self.client.get(reverse('request_list',args=[self.move.pk])).status_code,404)

    def test_mismatched_provider_request_rejected(self):
        second=Provider.objects.create(move=self.move,name='Cleaner',service_type='cleaner')
        item=QuoteRequest.objects.create(move=self.move,provider=self.provider,subject='Q',body='B')
        response=self.client.post(reverse('reply_add',args=[self.move.pk]),{'provider':second.pk,'request':item.pk,'kind':'text','pasted_text':'Hello'})
        self.assertEqual(response.status_code,200);self.assertFalse(QuoteReply.objects.exists())

    def test_bad_pdf_rejected(self):
        upload=SimpleUploadedFile('fake.pdf',b'not a pdf',content_type='application/pdf')
        response=self.client.post(reverse('reply_add',args=[self.move.pk]),{'provider':self.provider.pk,'kind':'pdf','file':upload})
        self.assertEqual(response.status_code,200);self.assertFalse(QuoteReply.objects.exists())

    def test_valid_pdf_extracts_text_and_download_is_private(self):
        import pymupdf
        doc=pymupdf.open();page=doc.new_page();page.insert_text((72,72),'Mover quote INR 1200');data=doc.tobytes();doc.close()
        upload=SimpleUploadedFile('quote.pdf',data,content_type='application/pdf')
        response=self.client.post(reverse('reply_add',args=[self.move.pk]),{'provider':self.provider.pk,'kind':'pdf','file':upload})
        self.assertEqual(response.status_code,302)
        reply=QuoteReply.objects.get();self.assertIn('Mover quote',reply.extracted_text)
        download=self.client.get(reverse('reply_file',args=[self.move.pk,reply.pk]))
        self.assertEqual(download.status_code,200);self.assertEqual(b''.join(download.streaming_content),data)
