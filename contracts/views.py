from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from approvals.models import Approval
from purchase_requests.models import PurchaseRequest

from .forms import ContractForm
from .models import Contract, ContractAttachment


MANAGE_ROLES = ('Administrator', 'Procurement Officer', 'Contract Manager')
VIEW_ALL_ROLES = (
    'Administrator',
    'Procurement Officer',
    'Contract Manager',
    'Approver',
    'Management Viewer',
)
EXPIRY_ALERT_DAYS = 30


def _can_manage(user):
    return user.is_superuser or user.groups.filter(name__in=MANAGE_ROLES).exists()


def _visible_contracts(user):
    contracts = Contract.objects.select_related(
        'purchase_request',
        'purchase_request__department',
        'purchase_request__requester',
        'quotation',
        'supplier',
    ).prefetch_related('attachments')
    if user.is_superuser or user.groups.filter(name__in=VIEW_ALL_ROLES).exists():
        return contracts
    return contracts.filter(purchase_request__requester=user)


@login_required
def contract_list(request):
    contracts = _visible_contracts(request.user)
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', 'active')
    today = timezone.localdate()
    alert_end = today + timedelta(days=EXPIRY_ALERT_DAYS)

    if query:
        contracts = contracts.filter(
            Q(reference_number__icontains=query)
            | Q(supplier__name__icontains=query)
            | Q(purchase_request__title__icontains=query)
        )
    if status == 'active':
        contracts = contracts.filter(status=Contract.Status.ACTIVE).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=today),
        )
    elif status == 'expiring':
        contracts = contracts.filter(
            status=Contract.Status.ACTIVE,
            end_date__gte=today,
            end_date__lte=alert_end,
        )
    elif status == 'expired':
        contracts = contracts.filter(
            status=Contract.Status.ACTIVE,
            end_date__lt=today,
        )
    elif status == 'closed':
        contracts = contracts.filter(
            status__in=(Contract.Status.CLOSED, Contract.Status.CANCELLED),
        )

    page_obj = Paginator(contracts, 10).get_page(request.GET.get('page'))
    return render(request, 'contracts/contract_list.html', {
        'contracts': page_obj.object_list,
        'page_obj': page_obj,
        'query': query,
        'status': status,
        'can_manage_contracts': _can_manage(request.user),
    })


@login_required
def contract_detail(request, pk):
    contract = get_object_or_404(_visible_contracts(request.user), pk=pk)
    return render(request, 'contracts/contract_detail.html', {
        'contract': contract,
        'can_manage_contracts': _can_manage(request.user),
    })


@login_required
def contract_create(request, request_pk):
    if not _can_manage(request.user):
        raise PermissionDenied

    purchase_request = get_object_or_404(PurchaseRequest, pk=request_pk)
    if purchase_request.status != PurchaseRequest.Status.APPROVED:
        messages.error(request, 'A contract can only be recorded for an approved request.')
        return redirect('purchase_requests:detail', pk=purchase_request.pk)
    if hasattr(purchase_request, 'contract'):
        return redirect('contracts:detail', pk=purchase_request.contract.pk)

    approval = purchase_request.approvals.filter(
        decision=Approval.Decision.APPROVED,
    ).select_related(
        'recommended_quotation',
        'recommended_quotation__supplier',
    ).order_by('-round_number').first()
    if approval is None:
        messages.error(request, 'An approved supplier recommendation is required before contract tracking.')
        return redirect('purchase_requests:detail', pk=purchase_request.pk)

    quotation = approval.recommended_quotation
    data = request.POST if request.method == 'POST' else None
    files = request.FILES if request.method == 'POST' else None
    form = ContractForm(
        data,
        files,
        recommended_quotation=quotation,
    )
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            locked_request = PurchaseRequest.objects.select_for_update().get(
                pk=purchase_request.pk,
            )
            if (
                locked_request.status != PurchaseRequest.Status.APPROVED
                or Contract.objects.filter(purchase_request=locked_request).exists()
            ):
                messages.error(request, 'This request is no longer available for contract creation.')
                return redirect('purchase_requests:detail', pk=locked_request.pk)

            contract = form.save(commit=False)
            contract.purchase_request = locked_request
            contract.quotation = quotation
            contract.supplier = quotation.supplier
            contract.created_by = request.user
            contract.save()
            document = form.cleaned_data['document']
            if document:
                ContractAttachment.objects.create(
                    contract=contract,
                    file=document,
                    original_name=document.name,
                    uploaded_by=request.user,
                )
            locked_request.status = PurchaseRequest.Status.ORDERED
            locked_request.save(update_fields=['status', 'updated_at'])

        messages.success(request, 'Contract or purchase order recorded.')
        return redirect('contracts:detail', pk=contract.pk)

    return render(request, 'contracts/contract_form.html', {
        'form': form,
        'purchase_request': purchase_request,
        'quotation': quotation,
        'title': 'Record contract or purchase order',
    })


@login_required
def attachment_download(request, pk):
    attachment = get_object_or_404(
        ContractAttachment.objects.select_related('contract').filter(
            contract__in=_visible_contracts(request.user),
        ),
        pk=pk,
    )
    return FileResponse(
        attachment.file.open('rb'),
        as_attachment=True,
        filename=attachment.original_name,
    )


@login_required
@require_POST
def contract_close(request, pk):
    if not _can_manage(request.user):
        raise PermissionDenied
    contract = get_object_or_404(Contract, pk=pk)
    with transaction.atomic():
        locked_contract = Contract.objects.select_for_update().get(pk=pk)
        if locked_contract.status != Contract.Status.ACTIVE:
            messages.info(request, 'This contract is already closed or cancelled.')
            return redirect('contracts:detail', pk=pk)
        locked_contract.status = Contract.Status.CLOSED
        locked_contract.save(update_fields=['status', 'updated_at'])
        purchase_request = PurchaseRequest.objects.select_for_update().get(
            pk=locked_contract.purchase_request_id,
        )
        purchase_request.status = PurchaseRequest.Status.COMPLETED
        purchase_request.save(update_fields=['status', 'updated_at'])

    messages.success(request, 'Contract closed and purchase request completed.')
    return redirect('contracts:detail', pk=pk)
