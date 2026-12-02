from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import SupplierForm
from .models import Supplier


def _can_manage_suppliers(user):
    return (
        user.is_superuser
        or user.groups.filter(
            name__in=('Administrator', 'Procurement Officer'),
        ).exists()
    )


def _require_supplier_manager(user):
    if not _can_manage_suppliers(user):
        raise PermissionDenied


@login_required
def supplier_list(request):
    suppliers = Supplier.objects.prefetch_related('categories')
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', 'active')

    if query:
        suppliers = suppliers.filter(
            Q(name__icontains=query)
            | Q(contact_person__icontains=query)
            | Q(contact_email__icontains=query)
        )
    if status == 'active':
        suppliers = suppliers.filter(is_active=True)
    elif status == 'inactive':
        suppliers = suppliers.filter(is_active=False)

    page_obj = Paginator(suppliers, 10).get_page(request.GET.get('page'))

    return render(request, 'suppliers/supplier_list.html', {
        'page_obj': page_obj,
        'suppliers': page_obj.object_list,
        'query': query,
        'status': status,
        'can_manage_suppliers': _can_manage_suppliers(request.user),
    })


@login_required
def supplier_detail(request, pk):
    supplier = get_object_or_404(
        Supplier.objects.prefetch_related('categories'),
        pk=pk,
    )
    return render(request, 'suppliers/supplier_detail.html', {
        'supplier': supplier,
        'can_manage_suppliers': _can_manage_suppliers(request.user),
    })


@login_required
def supplier_create(request):
    _require_supplier_manager(request.user)
    form = SupplierForm(request.POST or None)
    if form.is_valid():
        supplier = form.save()
        messages.success(request, 'Supplier added.')
        return redirect('suppliers:detail', pk=supplier.pk)
    return render(request, 'suppliers/supplier_form.html', {
        'form': form,
        'title': 'Add supplier',
    })


@login_required
def supplier_update(request, pk):
    _require_supplier_manager(request.user)
    supplier = get_object_or_404(Supplier, pk=pk)
    form = SupplierForm(request.POST or None, instance=supplier)
    if form.is_valid():
        form.save()
        messages.success(request, 'Supplier updated.')
        return redirect('suppliers:detail', pk=supplier.pk)
    return render(request, 'suppliers/supplier_form.html', {
        'form': form,
        'title': 'Edit supplier',
    })


@login_required
@require_POST
def supplier_toggle_active(request, pk):
    _require_supplier_manager(request.user)
    supplier = get_object_or_404(Supplier, pk=pk)
    supplier.is_active = not supplier.is_active
    supplier.save(update_fields=['is_active', 'updated_at'])
    action = 'activated' if supplier.is_active else 'deactivated'
    messages.success(request, f'Supplier {action}.')
    return redirect('suppliers:detail', pk=supplier.pk)
