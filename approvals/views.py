from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from purchase_requests.models import PurchaseRequest

from .forms import ApprovalAssignmentForm, ApprovalDecisionForm
from .models import Approval


MANAGE_ROLES = ('Administrator', 'Procurement Officer')
VIEW_ALL_ROLES = ('Administrator', 'Procurement Officer', 'Management Viewer')
ASSIGNABLE_STATUSES = (
    PurchaseRequest.Status.SUBMITTED,
    PurchaseRequest.Status.UNDER_REVIEW,
    PurchaseRequest.Status.QUOTATION_COLLECTION,
    PurchaseRequest.Status.COMPARISON_READY,
    PurchaseRequest.Status.RETURNED,
)


def _can_manage(user):
    return user.is_superuser or user.groups.filter(name__in=MANAGE_ROLES).exists()


def _visible_approvals(user):
    approvals = Approval.objects.select_related(
        'purchase_request',
        'purchase_request__department',
        'purchase_request__requester',
        'approver',
        'recommended_quotation',
        'recommended_quotation__supplier',
    )
    if user.is_superuser or user.groups.filter(name__in=VIEW_ALL_ROLES).exists():
        return approvals
    if user.groups.filter(name='Approver').exists():
        return approvals.filter(approver=user)
    return approvals.filter(purchase_request__requester=user)


@login_required
def approval_list(request):
    approvals = _visible_approvals(request.user)
    pending_count = approvals.filter(decision=Approval.Decision.PENDING).count()
    page_obj = Paginator(approvals, 10).get_page(request.GET.get('page'))
    return render(request, 'approvals/approval_list.html', {
        'approvals': page_obj.object_list,
        'page_obj': page_obj,
        'pending_count': pending_count,
    })


@login_required
def approval_detail(request, pk):
    approval = get_object_or_404(_visible_approvals(request.user), pk=pk)
    return render(request, 'approvals/approval_detail.html', {
        'approval': approval,
        'can_decide': (
            approval.approver_id == request.user.pk
            and approval.decision == Approval.Decision.PENDING
        ),
    })


@login_required
def approval_assign(request, request_pk):
    if not _can_manage(request.user):
        raise PermissionDenied

    purchase_request = get_object_or_404(PurchaseRequest, pk=request_pk)
    if purchase_request.status not in ASSIGNABLE_STATUSES:
        messages.error(request, 'This request is not ready to be assigned for approval.')
        return redirect('purchase_requests:detail', pk=purchase_request.pk)
    if not purchase_request.quotations.exists():
        messages.error(request, 'Record at least one quotation before assigning approval.')
        return redirect('purchase_requests:detail', pk=purchase_request.pk)

    data = request.POST if request.method == 'POST' else None
    form = ApprovalAssignmentForm(
        data,
        purchase_request=purchase_request,
    )
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            locked_request = PurchaseRequest.objects.select_for_update().get(
                pk=purchase_request.pk,
            )
            if (
                locked_request.status not in ASSIGNABLE_STATUSES
                or not locked_request.quotations.exists()
            ):
                messages.error(
                    request,
                    'This request is no longer ready for approval assignment.',
                )
                return redirect(
                    'purchase_requests:detail',
                    pk=locked_request.pk,
                )
            latest_round = Approval.objects.filter(
                purchase_request=locked_request,
            ).aggregate(max_round=Max('round_number'))['max_round'] or 0
            approval = form.save(commit=False)
            approval.purchase_request = locked_request
            approval.assigned_by = request.user
            approval.round_number = latest_round + 1
            approval.save()
            locked_request.status = PurchaseRequest.Status.PENDING_APPROVAL
            locked_request.save(update_fields=['status', 'updated_at'])

        messages.success(request, 'Request assigned for approval.')
        return redirect('approvals:detail', pk=approval.pk)

    return render(request, 'approvals/approval_assign.html', {
        'form': form,
        'purchase_request': purchase_request,
        'title': 'Assign for approval',
        'has_approvers': form.fields['approver'].queryset.exists(),
    })


@login_required
def approval_decide(request, pk):
    approval = get_object_or_404(
        Approval.objects.select_related('purchase_request'),
        pk=pk,
    )
    if approval.approver_id != request.user.pk:
        raise PermissionDenied
    if approval.decision != Approval.Decision.PENDING:
        messages.info(request, 'This approval has already been decided.')
        return redirect('approvals:detail', pk=approval.pk)

    form = ApprovalDecisionForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST':
        decision = request.POST.get('decision')
        valid_decisions = {
            Approval.Decision.APPROVED,
            Approval.Decision.REJECTED,
            Approval.Decision.RETURNED,
        }
        if decision not in valid_decisions:
            form.add_error(None, 'Choose approve, reject, or return.')
        elif form.is_valid():
            with transaction.atomic():
                locked_approval = Approval.objects.select_for_update().get(pk=pk)
                if locked_approval.decision != Approval.Decision.PENDING:
                    messages.info(request, 'This approval has already been decided.')
                    return redirect('approvals:detail', pk=pk)

                locked_request = PurchaseRequest.objects.select_for_update().get(
                    pk=locked_approval.purchase_request_id,
                )
                locked_approval.decision = decision
                locked_approval.comment = form.cleaned_data['comment'].strip()
                locked_approval.decided_at = timezone.now()
                locked_approval.save(update_fields=[
                    'decision',
                    'comment',
                    'decided_at',
                ])
                locked_request.status = {
                    Approval.Decision.APPROVED: PurchaseRequest.Status.APPROVED,
                    Approval.Decision.REJECTED: PurchaseRequest.Status.REJECTED,
                    Approval.Decision.RETURNED: PurchaseRequest.Status.RETURNED,
                }[decision]
                locked_request.save(update_fields=['status', 'updated_at'])

            messages.success(request, 'Approval decision recorded.')
            return redirect('approvals:detail', pk=pk)

    approval = get_object_or_404(_visible_approvals(request.user), pk=pk)
    return render(request, 'approvals/approval_detail.html', {
        'approval': approval,
        'can_decide': True,
        'form': form,
    })
