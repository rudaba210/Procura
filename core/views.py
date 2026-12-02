from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date

from approvals.models import Approval
from contracts.models import Contract
from core.models import Department
from purchase_requests.models import PurchaseRequest
from suppliers.models import Supplier


@login_required
def dashboard(request):
    requests = PurchaseRequest.objects.select_related(
        'department',
    ).prefetch_related('items')
    can_view_all = request.user.is_superuser or request.user.groups.filter(
        name__in=(
            'Administrator',
            'Procurement Officer',
            'Approver',
            'Contract Manager',
            'Management Viewer',
        ),
    ).exists()
    if not can_view_all:
        requests = requests.filter(requester=request.user)

    today = timezone.localdate()
    active_contracts = Contract.objects.filter(status=Contract.Status.ACTIVE).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today),
    )
    if not can_view_all:
        active_contracts = active_contracts.filter(
            purchase_request__requester=request.user,
        )
    expiring_contracts = active_contracts.filter(
        end_date__gte=today,
        end_date__lte=today + timedelta(days=30),
    )

    pending_approvals = Approval.objects.filter(
        decision=Approval.Decision.PENDING,
    )
    can_view_all_approval_counts = request.user.is_superuser or request.user.groups.filter(
        name__in=('Administrator', 'Procurement Officer', 'Management Viewer'),
    ).exists()
    if not can_view_all_approval_counts:
        if request.user.groups.filter(name='Approver').exists():
            pending_approvals = pending_approvals.filter(approver=request.user)
        else:
            pending_approvals = pending_approvals.filter(
                purchase_request__requester=request.user,
            )

    return render(request, 'core/dashboard.html', {
        'active_supplier_count': Supplier.objects.filter(is_active=True).count(),
        'active_contract_count': active_contracts.count(),
        'expiring_contract_count': expiring_contracts.count(),
        'total_request_count': requests.count(),
        'pending_approval_count': pending_approvals.count(),
        'recent_requests': requests[:5],
    })


@login_required
def reports(request):
    privileged_roles = (
        'Administrator',
        'Procurement Officer',
        'Management Viewer',
        'Contract Manager',
    )
    can_view_all = request.user.is_superuser or request.user.groups.filter(
        name__in=privileged_roles,
    ).exists()

    requests = PurchaseRequest.objects.select_related(
        'department',
        'requester',
    )
    contracts = Contract.objects.select_related(
        'purchase_request',
        'purchase_request__department',
        'supplier',
    )
    if not can_view_all:
        requests = requests.filter(requester=request.user)
        contracts = contracts.filter(purchase_request__requester=request.user)

    department_id = request.GET.get('department')
    status = request.GET.get('status')
    supplier_id = request.GET.get('supplier')
    date_from = parse_date(request.GET.get('date_from', '') or '')
    date_to = parse_date(request.GET.get('date_to', '') or '')

    if department_id:
        requests = requests.filter(department_id=department_id)
        contracts = contracts.filter(purchase_request__department_id=department_id)
    if status:
        requests = requests.filter(status=status)
    if supplier_id:
        contracts = contracts.filter(supplier_id=supplier_id)
    if date_from:
        requests = requests.filter(created_at__date__gte=date_from)
        contracts = contracts.filter(created_at__date__gte=date_from)
    if date_to:
        requests = requests.filter(created_at__date__lte=date_to)
        contracts = contracts.filter(created_at__date__lte=date_to)

    status_summary = list(
        requests.values('status')
        .annotate(count=Count('id'))
        .order_by('status')
    )
    for row in status_summary:
        row['label'] = dict(PurchaseRequest.Status.choices).get(row['status'], row['status'])

    spend_summary = list(
        contracts.values('currency')
        .annotate(total=Sum('contract_value'), count=Count('id'))
        .order_by('currency')
    )

    page_obj = Paginator(requests.order_by('-created_at'), 10).get_page(
        request.GET.get('page')
    )

    return render(request, 'core/reports.html', {
        'page_obj': page_obj,
        'departments': Department.objects.filter(is_active=True).order_by('name'),
        'suppliers': Supplier.objects.filter(is_active=True).order_by('name'),
        'statuses': PurchaseRequest.Status.choices,
        'status_summary': status_summary,
        'spend_summary': spend_summary,
        'contract_count': contracts.count(),
        'total_requests': requests.count(),
        'selected_department': department_id or '',
        'selected_status': status or '',
        'selected_supplier': supplier_id or '',
        'date_from': request.GET.get('date_from', ''),
        'date_to': request.GET.get('date_to', ''),
    })
