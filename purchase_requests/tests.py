from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import Department
from quotations.models import Quotation, QuotationItem
from suppliers.models import Supplier
from .models import Attachment, PurchaseRequest, PurchaseRequestItem


class PurchaseRequestTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='requester',
            password='test-password-123',
        )
        self.department = Department.objects.create(name='Operations')
        self.client.force_login(self.user)

    def _request_data(self, **overrides):
        data = {
            'title': 'Laptop purchase',
            'department': self.department.pk,
            'required_date': '2026-12-20',
            'purpose': 'Replace outdated staff laptops.',
            'currency': 'BDT',
            'items-TOTAL_FORMS': '1',
            'items-INITIAL_FORMS': '0',
            'items-MIN_NUM_FORMS': '1',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-description': 'Business laptop',
            'items-0-specification': '16 GB memory',
            'items-0-quantity': '2',
            'items-0-unit': 'piece',
            'items-0-required_date': '2026-12-20',
            'items-0-unit_estimate': '900.00',
        }
        data.update(overrides)
        return data

    def test_submit_request_with_item_and_calculated_total(self):
        response = self.client.post(
            reverse('purchase_requests:create'),
            self._request_data(action='submit'),
        )

        self.assertEqual(response.status_code, 302)
        purchase_request = PurchaseRequest.objects.get()
        self.assertRedirects(
            response,
            reverse('purchase_requests:detail', args=[purchase_request.pk]),
        )
        self.assertEqual(purchase_request.status, PurchaseRequest.Status.SUBMITTED)
        self.assertEqual(purchase_request.requester, self.user)
        self.assertEqual(purchase_request.estimated_total, 1800)
        self.assertEqual(purchase_request.currency, 'BDT')

    def test_request_requires_at_least_one_item(self):
        response = self.client.post(
            reverse('purchase_requests:create'),
            self._request_data(
                **{
                    'items-TOTAL_FORMS': '0',
                    'items-0-description': '',
                    'items-0-quantity': '',
                    'items-0-unit': '',
                    'items-0-required_date': '',
                },
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(PurchaseRequest.objects.exists())
        self.assertContains(response, 'Please submit at least 1 form')

    def test_requester_cannot_view_another_users_request(self):
        other_user = get_user_model().objects.create_user(
            username='other',
            password='test-password-123',
        )
        purchase_request = PurchaseRequest.objects.create(
            title='Private request',
            purpose='Private purpose',
            department=self.department,
            requester=other_user,
            required_date='2026-12-20',
        )

        response = self.client.get(
            reverse('purchase_requests:detail', args=[purchase_request.pk]),
        )

        self.assertEqual(response.status_code, 404)

    def test_owner_can_edit_and_resubmit_a_returned_request(self):
        purchase_request = PurchaseRequest.objects.create(
            title='Returned request',
            purpose='Original purpose.',
            department=self.department,
            requester=self.user,
            required_date='2026-12-20',
            status=PurchaseRequest.Status.RETURNED,
        )
        item = PurchaseRequestItem.objects.create(
            purchase_request=purchase_request,
            description='Original item',
            quantity='1',
            unit='piece',
            required_date='2026-12-20',
        )
        response = self.client.post(
            reverse('purchase_requests:update', args=[purchase_request.pk]),
            {
                'title': 'Updated request',
                'department': self.department.pk,
                'required_date': '2026-12-22',
                'purpose': 'Clarified business purpose.',
                'currency': 'BDT',
                'action': 'submit',
                'items-TOTAL_FORMS': '1',
                'items-INITIAL_FORMS': '1',
                'items-MIN_NUM_FORMS': '1',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-id': item.pk,
                'items-0-purchase_request': purchase_request.pk,
                'items-0-description': 'Updated item',
                'items-0-specification': '',
                'items-0-quantity': '2',
                'items-0-unit': 'piece',
                'items-0-required_date': '2026-12-22',
                'items-0-unit_estimate': '',
            },
        )

        purchase_request.refresh_from_db()
        item.refresh_from_db()
        self.assertRedirects(
            response,
            reverse('purchase_requests:detail', args=[purchase_request.pk]),
        )
        self.assertEqual(purchase_request.status, PurchaseRequest.Status.SUBMITTED)
        self.assertEqual(item.description, 'Updated item')

    def test_returned_request_cannot_change_an_item_already_quoted(self):
        purchase_request = PurchaseRequest.objects.create(
            title='Returned request',
            purpose='Original purpose.',
            department=self.department,
            requester=self.user,
            required_date='2026-12-20',
            status=PurchaseRequest.Status.RETURNED,
        )
        item = PurchaseRequestItem.objects.create(
            purchase_request=purchase_request,
            description='Quoted item',
            quantity='1',
            unit='piece',
            required_date='2026-12-20',
        )
        supplier = Supplier.objects.create(name='Northwind')
        quotation = Quotation.objects.create(
            purchase_request=purchase_request,
            supplier=supplier,
            quotation_number='NW-1',
            currency='BDT',
            valid_until='2027-01-15',
            created_by=self.user,
        )
        QuotationItem.objects.create(
            quotation=quotation,
            purchase_request_item=item,
            unit_price='100.00',
        )

        response = self.client.post(
            reverse('purchase_requests:update', args=[purchase_request.pk]),
            {
                'title': 'Returned request',
                'department': self.department.pk,
                'required_date': '2026-12-20',
                'purpose': 'Clarified purpose.',
                'currency': 'BDT',
                'action': 'submit',
                'items-TOTAL_FORMS': '1',
                'items-INITIAL_FORMS': '1',
                'items-MIN_NUM_FORMS': '1',
                'items-MAX_NUM_FORMS': '1000',
                'items-0-id': item.pk,
                'items-0-purchase_request': purchase_request.pk,
                'items-0-description': 'Changed quoted item',
                'items-0-specification': '',
                'items-0-quantity': '2',
                'items-0-unit': 'piece',
                'items-0-required_date': '2026-12-20',
                'items-0-unit_estimate': '',
            },
        )

        item.refresh_from_db()
        purchase_request.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'cannot be changed or removed')
        self.assertEqual(item.description, 'Quoted item')
        self.assertEqual(purchase_request.status, PurchaseRequest.Status.RETURNED)

    def test_allowed_attachment_upload_is_downloadable_only_by_request_owner(self):
        data = self._request_data(action='draft')
        data['attachments'] = SimpleUploadedFile(
            'specification.pdf',
            b'%PDF-1.4 sample',
            content_type='application/pdf',
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse('purchase_requests:create'),
                    data,
                )
                purchase_request = PurchaseRequest.objects.get()
                attachment = Attachment.objects.get()
                download = self.client.get(
                    reverse(
                        'purchase_requests:attachment-download',
                        args=[attachment.pk],
                    ),
                )

                self.assertRedirects(
                    response,
                    reverse('purchase_requests:detail', args=[purchase_request.pk]),
                )
                self.assertEqual(download.status_code, 200)
                self.assertEqual(b''.join(download.streaming_content), b'%PDF-1.4 sample')

                other_user = get_user_model().objects.create_user(
                    username='other',
                    password='test-password-123',
                )
                self.client.force_login(other_user)
                denied = self.client.get(
                    reverse(
                        'purchase_requests:attachment-download',
                        args=[attachment.pk],
                    ),
                )
                self.assertEqual(denied.status_code, 404)

    def test_unsupported_attachment_type_is_rejected(self):
        data = self._request_data(action='draft')
        data['attachments'] = SimpleUploadedFile(
            'program.exe',
            b'not an allowed document',
            content_type='application/octet-stream',
        )

        response = self.client.post(
            reverse('purchase_requests:create'),
            data,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(PurchaseRequest.objects.exists())
        self.assertContains(response, 'File extension')
