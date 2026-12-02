from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from core.models import Department
from purchase_requests.models import PurchaseRequest, PurchaseRequestItem
from quotations.models import Quotation, QuotationItem
from suppliers.models import Supplier

from .models import Approval


class ApprovalWorkflowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.officer = user_model.objects.create_user(
            username='officer',
            password='test-password-123',
        )
        self.officer.groups.add(Group.objects.get(name='Procurement Officer'))
        self.approver = user_model.objects.create_user(
            username='approver',
            password='test-password-123',
        )
        self.approver.groups.add(Group.objects.get(name='Approver'))
        self.requester = user_model.objects.create_user(
            username='requester',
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
            status=PurchaseRequest.Status.QUOTATION_COLLECTION,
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
            created_by=self.officer,
        )
        QuotationItem.objects.create(
            quotation=self.quotation,
            purchase_request_item=self.request_item,
            unit_price='1000.00',
        )

    def _create_approval(self):
        return Approval.objects.create(
            purchase_request=self.purchase_request,
            round_number=1,
            approver=self.approver,
            assigned_by=self.officer,
            recommended_quotation=self.quotation,
            recommendation_reason='Best fit for the required delivery date.',
        )

    def test_procurement_assigns_a_recommendation_to_an_active_approver(self):
        self.client.force_login(self.officer)

        response = self.client.post(
            reverse(
                'approvals:assign',
                args=[self.purchase_request.pk],
            ),
            {
                'approver': self.approver.pk,
                'recommended_quotation': self.quotation.pk,
                'recommendation_reason': 'Best fit for delivery.',
            },
        )

        approval = Approval.objects.get()
        self.purchase_request.refresh_from_db()
        self.assertRedirects(
            response,
            reverse('approvals:detail', args=[approval.pk]),
        )
        self.assertEqual(approval.approver, self.approver)
        self.assertEqual(self.purchase_request.status, PurchaseRequest.Status.PENDING_APPROVAL)

    def test_procurement_can_open_assignment_form(self):
        self.client.force_login(self.officer)

        response = self.client.get(
            reverse(
                'approvals:assign',
                args=[self.purchase_request.pk],
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Approver:')
        self.assertContains(response, 'Recommended quotation:')

    def test_approver_can_approve_and_request_status_updates(self):
        approval = self._create_approval()
        self.purchase_request.status = PurchaseRequest.Status.PENDING_APPROVAL
        self.purchase_request.save(update_fields=['status', 'updated_at'])
        self.client.force_login(self.approver)

        response = self.client.post(
            reverse('approvals:decide', args=[approval.pk]),
            {'decision': Approval.Decision.APPROVED, 'comment': 'Approved.'},
        )

        approval.refresh_from_db()
        self.purchase_request.refresh_from_db()
        self.assertRedirects(response, reverse('approvals:detail', args=[approval.pk]))
        self.assertEqual(approval.decision, Approval.Decision.APPROVED)
        self.assertEqual(approval.comment, 'Approved.')
        self.assertIsNotNone(approval.decided_at)
        self.assertEqual(self.purchase_request.status, PurchaseRequest.Status.APPROVED)

    def test_reject_and_return_require_comments(self):
        approval = self._create_approval()
        self.purchase_request.status = PurchaseRequest.Status.PENDING_APPROVAL
        self.purchase_request.save(update_fields=['status', 'updated_at'])
        self.client.force_login(self.approver)
        decision_url = reverse('approvals:decide', args=[approval.pk])

        reject_response = self.client.post(
            decision_url,
            {'decision': Approval.Decision.REJECTED, 'comment': ''},
        )
        self.assertEqual(reject_response.status_code, 200)
        approval.refresh_from_db()
        self.assertEqual(approval.decision, Approval.Decision.PENDING)

        return_response = self.client.post(
            decision_url,
            {'decision': Approval.Decision.RETURNED, 'comment': 'Please clarify the need.'},
        )
        self.assertRedirects(
            return_response,
            reverse('approvals:detail', args=[approval.pk]),
        )
        approval.refresh_from_db()
        self.purchase_request.refresh_from_db()
        self.assertEqual(approval.decision, Approval.Decision.RETURNED)
        self.assertEqual(self.purchase_request.status, PurchaseRequest.Status.RETURNED)

    def test_only_the_assigned_approver_can_decide(self):
        approval = self._create_approval()
        self.client.force_login(self.requester)

        response = self.client.post(
            reverse('approvals:decide', args=[approval.pk]),
            {'decision': Approval.Decision.APPROVED},
        )

        self.assertEqual(response.status_code, 403)
        approval.refresh_from_db()
        self.assertEqual(approval.decision, Approval.Decision.PENDING)

    def test_requester_cannot_assign_approval(self):
        self.client.force_login(self.requester)

        response = self.client.get(
            reverse(
                'approvals:assign',
                args=[self.purchase_request.pk],
            ),
        )

        self.assertEqual(response.status_code, 403)

    def test_assigned_approver_sees_task_and_decision_controls(self):
        approval = self._create_approval()
        self.client.force_login(self.approver)

        list_response = self.client.get(reverse('approvals:list'))
        detail_response = self.client.get(
            reverse('approvals:detail', args=[approval.pk]),
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertContains(list_response, 'Laptop purchase')
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, 'Approve')
        self.assertContains(detail_response, 'Return for changes')
