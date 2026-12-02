from django.contrib import admin
from .models import Contract, ContractAttachment


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = (
        'reference_number',
        'purchase_request',
        'supplier',
        'contract_value',
        'currency',
        'start_date',
        'end_date',
        'status',
    )
    list_filter = ('reference_type', 'status', 'currency')
    search_fields = (
        'reference_number',
        'supplier__name',
        'purchase_request__title',
    )
    readonly_fields = ('created_by', 'created_at', 'updated_at')


@admin.register(ContractAttachment)
class ContractAttachmentAdmin(admin.ModelAdmin):
    list_display = ('original_name', 'contract', 'uploaded_by', 'uploaded_at')
    readonly_fields = ('file', 'original_name', 'uploaded_by', 'uploaded_at')
