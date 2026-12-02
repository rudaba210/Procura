from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import Department
from purchase_requests.models import PurchaseRequest, PurchaseRequestItem
from suppliers.models import Supplier

from .models import Quotation, QuotationAttachment


class QuotationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.officer = user_model.objects.create_user(
            username='officer',
            password='test-password-123',
        )
        self.officer.groups.add(Group.objects.get(name='Procurement Officer'))
        self.requester = user_model.objects.create_user(
            username='requester',
            password='test-password-123',
        )
        self.department = Department.objects.create(name='Operations')
        self.supplier = Supplier.objects.create(
            name='Northwind Supplies',
            contact_email='sales@example.com',
        )
        self.purchase_request = PurchaseRequest.objects.create(
            title='Laptop purchase',
            purpose='Replace old equipment.',
            department=self.department,
            requester=self.requester,
            required_date='2026-12-20',
            currency='BDT',
            status=PurchaseRequest.Status.SUBMITTED,
        )
        self.request_item = PurchaseRequestItem.objects.create(
            purchase_request=self.purchase_request,
            description='Business laptop',
            specification='16 GB memory',
            quantity='3',
            unit='piece',
            required_date='2026-12-20',
        )
        self.client.force_login(self.officer)

    def _quotation_data(self, **overrides):
        data = {
            'supplier': self.supplier.pk,
            'quotation_number': 'NW-2026-100',
            'currency': 'BDT',
            'valid_until': '2027-01-15',
            'delivery_days': '12',
            'payment_terms': 'Net 30',
            'warranty': 'One year',
            'tax_amount': '150.00',
            'discount_amount': '100.00',
            'items-TOTAL_FORMS': '1',
            'items-INITIAL_FORMS': '0',
            'items-MIN_NUM_FORMS': '1',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-purchase_request_item': self.request_item.pk,
            'items-0-unit_price': '1000.00',
        }
        data.update(overrides)
        return data

    def test_procurement_officer_records_calculated_quotation(self):
        data = self._quotation_data()

        response = self.client.post(
            reverse(
                'quotations:create',
                args=[self.purchase_request.pk],
            ),
            data,
        )

        quotation = Quotation.objects.get()
        self.assertRedirects(
            response,
            reverse('quotations:detail', args=[quotation.pk]),
        )
        self.assertEqual(quotation.created_by, self.officer)
        self.assertEqual(quotation.subtotal, 3000)
        self.assertEqual(quotation.total_amount, 3050)

    def test_quotation_document_is_uploaded_and_protected(self):
        data = self._quotation_data()
        data['document'] = SimpleUploadedFile(
            'northwind-offer.pdf',
            b'%PDF-1.4 offer',
            content_type='application/pdf',
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse(
                        'quotations:create',
                        args=[self.purchase_request.pk],
                    ),
                    data,
                )
                quotation = Quotation.objects.get()
                attachment = QuotationAttachment.objects.get()
                download = self.client.get(
                    reverse(
                        'quotations:attachment-download',
                        args=[attachment.pk],
                    ),
                )

                self.assertRedirects(
                    response,
                    reverse('quotations:detail', args=[quotation.pk]),
                )
                self.assertEqual(download.status_code, 200)
                self.assertEqual(
                    b''.join(download.streaming_content),
                    b'%PDF-1.4 offer',
                )
                download.close()

                other_user = get_user_model().objects.create_user(
                    username='other',
                    password='test-password-123',
                )
                self.client.force_login(other_user)
                denied = self.client.get(
                    reverse(
                        'quotations:attachment-download',
                        args=[attachment.pk],
                    ),
                )
                self.assertEqual(denied.status_code, 404)

    def test_requester_cannot_record_quotation(self):
        self.client.force_login(self.requester)

        response = self.client.get(
            reverse(
                'quotations:create',
                args=[self.purchase_request.pk],
            ),
        )

        self.assertEqual(response.status_code, 403)

    def test_discount_cannot_exceed_quotation_value(self):
        response = self.client.post(
            reverse(
                'quotations:create',
                args=[self.purchase_request.pk],
            ),
            self._quotation_data(discount_amount='4000.00'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Quotation.objects.exists())
        self.assertContains(response, 'Discount cannot exceed')

    def test_cannot_quote_item_from_another_request(self):
        other_request = PurchaseRequest.objects.create(
            title='Other request',
            purpose='Separate purchase.',
            department=self.department,
            requester=self.requester,
            required_date='2026-12-20',
        )
        other_item = PurchaseRequestItem.objects.create(
            purchase_request=other_request,
            description='Different item',
            quantity='1',
            unit='unit',
            required_date='2026-12-20',
        )
        response = self.client.post(
            reverse(
                'quotations:create',
                args=[self.purchase_request.pk],
            ),
            self._quotation_data(**{
                'items-0-purchase_request_item': other_item.pk,
            }),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Quotation.objects.exists())
