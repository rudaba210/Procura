from django.contrib import admin
from .models import Approval


@admin.register(Approval)
class ApprovalAdmin(admin.ModelAdmin):
    list_display = (
        'purchase_request',
        'round_number',
        'approver',
        'decision',
        'assigned_at',
        'decided_at',
    )
    list_filter = ('decision', 'assigned_at')
    search_fields = (
        'purchase_request__title',
        'approver__username',
        'recommendation_quotation__quotation_number',
    )
    readonly_fields = (
        'purchase_request',
        'round_number',
        'approver',
        'assigned_by',
        'recommended_quotation',
        'recommendation_reason',
        'decision',
        'comment',
        'assigned_at',
        'decided_at',
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
