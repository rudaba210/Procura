from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .forms import PurchaseRequestForm, PurchaseRequestItemFormSet
from .models import Attachment, PurchaseRequest


READ_ALL_ROLES = (
    'Administrator',
    'Procurement Officer',
    'Approver',
    'Contract Manager',
    'Management Viewer',
)


def _can_view_all(user):
    return user.is_superuser or user.groups.filter(name__in=READ_ALL_ROLES).exists()


def _visible_requests(user):
    requests = PurchaseRequest.objects.select_related(
        'department',
        'requester',
    ).prefetch_related('items')
    if _can_view_all(user):
        return requests
    return requests.filter(requester=user)


@login_required
def request_list(request):
    return render(request, 'purchase_requests/request_list.html', {
        'purchase_requests': _visible_requests(request.user),
    })


@login_required
def request_detail(request, pk):
    purchase_request = get_object_or_404(_visible_requests(request.user), pk=pk)
    can_manage_approvals = (
        request.user.is_superuser
        or request.user.groups.filter(
            name__in=('Administrator', 'Procurement Officer'),
        ).exists()
    )
    can_edit_request = (
        purchase_request.status in (
            PurchaseRequest.Status.DRAFT,
            PurchaseRequest.Status.RETURNED,
        )
        and (
            purchase_request.requester_id == request.user.pk
            or request.user.is_superuser
        )
    )
    contract = getattr(purchase_request, 'contract', None)
    can_manage_contracts = (
        request.user.is_superuser
        or request.user.groups.filter(
            name__in=('Administrator', 'Procurement Officer', 'Contract Manager'),
        ).exists()
    )
    return render(request, 'purchase_requests/request_detail.html', {
        'purchase_request': purchase_request,
        'can_edit_request': can_edit_request,
        'contract': contract,
        'can_create_contract': (
            can_manage_contracts
            and purchase_request.status == PurchaseRequest.Status.APPROVED
            and contract is None
        ),
        'can_manage_quotations': (
            request.user.is_superuser
            or request.user.groups.filter(
                name__in=('Administrator', 'Procurement Officer'),
            ).exists()
        ),
        'approval_history': purchase_request.approvals.select_related(
            'approver',
            'assigned_by',
            'recommended_quotation__supplier',
        ),
        'can_assign_approval_now': (
            can_manage_approvals
            and purchase_request.status in (
                PurchaseRequest.Status.SUBMITTED,
                PurchaseRequest.Status.UNDER_REVIEW,
                PurchaseRequest.Status.QUOTATION_COLLECTION,
                PurchaseRequest.Status.COMPARISON_READY,
                PurchaseRequest.Status.RETURNED,
            )
            and purchase_request.quotations.exists()
        ),
    })


@login_required
def attachment_download(request, pk):
    attachment = get_object_or_404(
        Attachment.objects.select_related('purchase_request').filter(
            purchase_request__in=_visible_requests(request.user),
        ),
        pk=pk,
    )
    return FileResponse(
        attachment.file.open('rb'),
        as_attachment=True,
        filename=attachment.original_name,
    )


@login_required
def request_create(request):
    data = request.POST if request.method == 'POST' else None
    files = request.FILES if request.method == 'POST' else None
    form = PurchaseRequestForm(data, files)
    formset = PurchaseRequestItemFormSet(
        data,
        prefix='items',
    )

    if request.method == 'POST' and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            purchase_request = form.save(commit=False)
            purchase_request.requester = request.user
            if request.POST.get('action') == 'submit':
                purchase_request.status = PurchaseRequest.Status.SUBMITTED
            purchase_request.save()
            formset.instance = purchase_request
            formset.save()
            for upload in form.cleaned_data['attachments']:
                Attachment.objects.create(
                    purchase_request=purchase_request,
                    file=upload,
                    original_name=upload.name,
                    uploaded_by=request.user,
                )

        if purchase_request.status == PurchaseRequest.Status.SUBMITTED:
            messages.success(request, 'Purchase request submitted.')
        else:
            messages.success(request, 'Purchase request saved as a draft.')
        return redirect('purchase_requests:detail', pk=purchase_request.pk)

    return render(request, 'purchase_requests/request_form.html', {
        'form': form,
        'formset': formset,
        'title': 'New purchase request',
        'has_departments': form.fields['department'].queryset.exists(),
    })


@login_required
def request_update(request, pk):
    editable_requests = PurchaseRequest.objects.filter(
        status__in=(
            PurchaseRequest.Status.DRAFT,
            PurchaseRequest.Status.RETURNED,
        ),
    )
    if not request.user.is_superuser:
        editable_requests = editable_requests.filter(requester=request.user)
    purchase_request = get_object_or_404(editable_requests, pk=pk)

    data = request.POST if request.method == 'POST' else None
    files = request.FILES if request.method == 'POST' else None
    form = PurchaseRequestForm(data, files, instance=purchase_request)
    formset = PurchaseRequestItemFormSet(
        data,
        instance=purchase_request,
        prefix='items',
    )

    if request.method == 'POST' and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            purchase_request = form.save(commit=False)
            purchase_request.status = (
                PurchaseRequest.Status.SUBMITTED
                if request.POST.get('action') == 'submit'
                else PurchaseRequest.Status.DRAFT
            )
            purchase_request.save()
            formset.instance = purchase_request
            formset.save()
            for upload in form.cleaned_data['attachments']:
                Attachment.objects.create(
                    purchase_request=purchase_request,
                    file=upload,
                    original_name=upload.name,
                    uploaded_by=request.user,
                )

        if purchase_request.status == PurchaseRequest.Status.SUBMITTED:
            messages.success(request, 'Purchase request resubmitted.')
        else:
            messages.success(request, 'Purchase request saved as a draft.')
        return redirect('purchase_requests:detail', pk=purchase_request.pk)

    return render(request, 'purchase_requests/request_form.html', {
        'form': form,
        'formset': formset,
        'title': 'Edit purchase request',
        'purchase_request': purchase_request,
        'has_departments': form.fields['department'].queryset.exists(),
    })
