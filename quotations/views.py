from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render

from purchase_requests.models import PurchaseRequest

from .forms import QuotationForm, QuotationItemFormSet
from .models import Quotation, QuotationAttachment


MANAGE_ROLES = ('Administrator', 'Procurement Officer')
VIEW_ALL_ROLES = (
    'Administrator',
    'Procurement Officer',
    'Approver',
    'Contract Manager',
    'Management Viewer',
)


def _can_manage(user):
    return user.is_superuser or user.groups.filter(name__in=MANAGE_ROLES).exists()


def _visible_requests(user):
    requests = PurchaseRequest.objects.select_related(
        'department',
        'requester',
    ).prefetch_related('items')
    if user.is_superuser or user.groups.filter(name__in=VIEW_ALL_ROLES).exists():
        return requests
    return requests.filter(requester=user)


def _visible_quotations(user):
    quotations = Quotation.objects.select_related(
        'purchase_request',
        'purchase_request__department',
        'supplier',
    ).prefetch_related('items', 'items__purchase_request_item')
    if user.is_superuser or user.groups.filter(name__in=VIEW_ALL_ROLES).exists():
        return quotations
    return quotations.filter(purchase_request__requester=user)


@login_required
def quotation_list(request):
    quotations = _visible_quotations(request.user)
    query = request.GET.get('q', '').strip()
    if query:
        quotations = quotations.filter(
            Q(quotation_number__icontains=query)
            | Q(supplier__name__icontains=query)
            | Q(purchase_request__title__icontains=query)
        )
    page_obj = Paginator(quotations, 10).get_page(request.GET.get('page'))
    return render(request, 'quotations/quotation_list.html', {
        'page_obj': page_obj,
        'quotations': page_obj.object_list,
        'query': query,
        'can_manage_quotations': _can_manage(request.user),
    })


@login_required
def quotation_detail(request, pk):
    quotation = get_object_or_404(
        _visible_quotations(request.user),
        pk=pk,
    )
    return render(request, 'quotations/quotation_detail.html', {
        'quotation': quotation,
        'can_manage_quotations': _can_manage(request.user),
    })


@login_required
def attachment_download(request, pk):
    attachment = get_object_or_404(
        QuotationAttachment.objects.select_related('quotation').filter(
            quotation__in=_visible_quotations(request.user),
        ),
        pk=pk,
    )
    return FileResponse(
        attachment.file.open('rb'),
        as_attachment=True,
        filename=attachment.original_name,
    )


@login_required
def quotation_create(request, request_pk):
    if not _can_manage(request.user):
        raise PermissionDenied

    purchase_request = get_object_or_404(
        _visible_requests(request.user),
        pk=request_pk,
    )
    if not purchase_request.items.exists():
        messages.error(request, 'Add at least one request item before recording quotations.')
        return redirect('purchase_requests:detail', pk=purchase_request.pk)

    quotation = Quotation(purchase_request=purchase_request)
    data = request.POST if request.method == 'POST' else None
    files = request.FILES if request.method == 'POST' else None
    form = QuotationForm(
        data,
        files,
        purchase_request=purchase_request,
        instance=quotation,
    )
    formset = QuotationItemFormSet(
        data,
        instance=quotation,
        request_items=purchase_request.items.all(),
        prefix='items',
    )

    if request.method == 'POST':
        form_is_valid = form.is_valid()
        items_are_valid = formset.is_valid()
        if form_is_valid and items_are_valid:
            subtotal = sum(
                (
                    form_data['purchase_request_item'].quantity
                    * form_data['unit_price']
                    for form_data in (
                        item_form.cleaned_data
                        for item_form in formset.forms
                        if item_form.cleaned_data
                        and not item_form.cleaned_data.get('DELETE')
                    )
                ),
                start=0,
            )
            total_before_discount = subtotal + form.cleaned_data['tax_amount']
            if form.cleaned_data['discount_amount'] > total_before_discount:
                form.add_error(
                    'discount_amount',
                    'Discount cannot exceed the subtotal plus tax.',
                )
            else:
                with transaction.atomic():
                    quotation = form.save(commit=False)
                    quotation.purchase_request = purchase_request
                    quotation.created_by = request.user
                    quotation.save()
                    for quotation_item in formset.save(commit=False):
                        quotation_item.quotation = quotation
                        quotation_item.save()
                    document = form.cleaned_data['document']
                    if document:
                        QuotationAttachment.objects.create(
                            quotation=quotation,
                            file=document,
                            original_name=document.name,
                            uploaded_by=request.user,
                        )

                messages.success(request, 'Quotation recorded.')
                return redirect('quotations:detail', pk=quotation.pk)

    return render(request, 'quotations/quotation_form.html', {
        'form': form,
        'formset': formset,
        'purchase_request': purchase_request,
        'title': 'Record quotation',
    })
