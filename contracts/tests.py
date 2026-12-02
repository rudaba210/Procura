from datetime import timedelta
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from approvals.models import Approval
from core.models import Department
from purchase_requests.models import PurchaseRequest, PurchaseRequestItem
from quotations.models import Quotation, QuotationItem
from suppliers.models import Supplier

from .models import Contract, ContractAttachment


class ContractWorkflowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.manager = user_model.objects.create_user(
            username='contract-manager',
            password='test-password-123',
        )
        self.manager.groups.add(Group.objects.get(name='Contract Manager'))
        self.approver = user_model.objects.create_user(
            username='approver',
            password='test-password-123',
        )
        self.approver.groups.add(Group.objects.get(name='Approver'))
        self.requester = user_model.objects.create_user(
            username='requester',
            password='test-password-123',
        )
        self.outsider = user_model.objects.create_user(
            username='outsider',
            password='test-password-123',
        )
        self.department = Department.objects.create(name='Operations')
        self.supplier = Supplier.objects.create(name='Northwind Supplies')
        self.purchase_request = PurchaseRequest.objects.create(
            title='Laptop purchase',
            purpose='Replace old equipment.',
            department=self.department,
            requester=self.requester,
            required_date='2026-12-20',
            currency='BDT',
            status=PurchaseRequest.Status.APPROVED,
        )
        self.request_item = PurchaseRequestItem.objects.create(
            purchase_request=self.purchase_request,
            description='Business laptop',
            quantity='2',
            unit='piece',
            required_date='2026-12-20',
        )
        self.quotation = Quotation.objects.create(
            purchase_request=self.purchase_request,
            supplier=self.supplier,
            quotation_number='NW-100',
            currency='BDT',
            valid_until='2027-01-15',
            created_by=self.manager,
        )
        QuotationItem.objects.create(
            quotation=self.quotation,
            purchase_request_item=self.request_item,
            unit_price='1000.00',
        )
        Approval.objects.create(
            purchase_request=self.purchase_request,
            round_number=1,
            approver=self.approver,
            assigned_by=self.manager,
            recommended_quotation=self.quotation,
            recommendation_reason='Best fit for delivery.',
            decision=Approval.Decision.APPROVED,
        )
        self.client.force_login(self.manager)

    def _contract_data(self, **overrides):
        data = {
            'reference_type': Contract.ReferenceType.PURCHASE_ORDER,
            'reference_number': 'PO-2026-100',
            'contract_value': '2000.00',
            'currency': 'BDT',
            'start_date': '2026-12-01',
            'end_date': '2027-12-01',
            'notes': 'Annual supply order.',
        }
        data.update(overrides)
        return data

    def test_manager_records_contract_for_approved_recommendation(self):
        response = self.client.post(
            reverse(
                'contracts:create',
                args=[self.purchase_request.pk],
            ),
            self._contract_data(),
        )

        contract = Contract.objects.get()
        self.purchase_request.refresh_from_db()
        self.assertRedirects(
            response,
            reverse('contracts:detail', args=[contract.pk]),
        )
        self.assertEqual(contract.quotation, self.quotation)
        self.assertEqual(contract.supplier, self.supplier)
        self.assertEqual(contract.created_by, self.manager)
        self.assertEqual(
            self.purchase_request.status,
            PurchaseRequest.Status.ORDERED,
        )

    def test_contract_cannot_be_recorded_before_approval(self):
        self.purchase_request.status = PurchaseRequest.Status.SUBMITTED
        self.purchase_request.save(update_fields=['status', 'updated_at'])

        response = self.client.post(
            reverse(
                'contracts:create',
                args=[self.purchase_request.pk],
            ),
            self._contract_data(),
        )

        self.assertRedirects(
            response,
            reverse('purchase_requests:detail', args=[self.purchase_request.pk]),
        )
        self.assertFalse(Contract.objects.exists())

    def test_end_date_must_not_precede_start_date(self):
        response = self.client.post(
            reverse(
                'contracts:create',
                args=[self.purchase_request.pk],
            ),
            self._contract_data(
                start_date='2027-01-01',
                end_date='2026-12-01',
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Contract.objects.exists())
        self.assertContains(response, 'End date cannot be earlier')

    def test_closing_contract_completes_request(self):
        contract = self._create_contract()

        response = self.client.post(
            reverse('contracts:close', args=[contract.pk]),
        )

        contract.refresh_from_db()
        self.purchase_request.refresh_from_db()
        self.assertRedirects(
            response,
            reverse('contracts:detail', args=[contract.pk]),
        )
        self.assertEqual(contract.status, Contract.Status.CLOSED)
        self.assertEqual(
            self.purchase_request.status,
            PurchaseRequest.Status.COMPLETED,
        )

    def test_expiry_status_is_derived_from_dates(self):
        today = timezone.localdate()
        expiring_contract = self._create_contract(
            reference_number='PO-EXPIRING',
            end_date=today + timedelta(days=10),
        )

        self.assertTrue(expiring_contract.is_expiring_soon)
        self.assertEqual(expiring_contract.expiry_status_label, 'Expiring soon')

        expiring_contract.end_date = today - timedelta(days=1)
        expiring_contract.save(update_fields=['end_date', 'updated_at'])
        self.assertEqual(expiring_contract.effective_status, 'expired')

    def test_contract_document_download_requires_request_access(self):
        data = self._contract_data()
        data['document'] = SimpleUploadedFile(
            'signed-order.pdf',
            b'%PDF-1.4 contract',
            content_type='application/pdf',
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse(
                        'contracts:create',
                        args=[self.purchase_request.pk],
                    ),
                    data,
                )
                contract = Contract.objects.get()
                attachment = ContractAttachment.objects.get()
                download = self.client.get(
                    reverse(
                        'contracts:attachment-download',
                        args=[attachment.pk],
                    ),
                )
                self.assertRedirects(
                    response,
                    reverse('contracts:detail', args=[contract.pk]),
                )
                self.assertEqual(download.status_code, 200)
                self.assertEqual(
                    b''.join(download.streaming_content),
                    b'%PDF-1.4 contract',
                )
                download.close()

                self.client.force_login(self.outsider)
                denied = self.client.get(
                    reverse(
                        'contracts:attachment-download',
                        args=[attachment.pk],
                    ),
                )
                self.assertEqual(denied.status_code, 404)
                denied.close()
                download.close()

    def _create_contract(self, **overrides):
        data = {
            'reference_type': Contract.ReferenceType.PURCHASE_ORDER,
            'reference_number': 'PO-2026-100',
            'contract_value': '2000.00',
            'currency': 'BDT',
            'start_date': timezone.localdate(),
            'end_date': timezone.localdate() + timedelta(days=180),
            'created_by': self.manager,
        }
        data.update(overrides)
        return Contract.objects.create(
            purchase_request=self.purchase_request,
            quotation=self.quotation,
            supplier=self.supplier,
            **data,
        )
