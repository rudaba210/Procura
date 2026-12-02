from django.contrib import admin
from .models import Quotation, QuotationAttachment, QuotationItem


class QuotationItemInline(admin.TabularInline):
    model = QuotationItem
    extra = 0


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = (
        'quotation_number',
        'purchase_request',
        'supplier',
        'currency',
        'valid_until',
        'created_by',
    )
    list_filter = ('currency', 'valid_until')
    search_fields = (
        'quotation_number',
        'supplier__name',
        'purchase_request__title',
    )
    inlines = (QuotationItemInline,)


@admin.register(QuotationAttachment)
class QuotationAttachmentAdmin(admin.ModelAdmin):
    list_display = ('original_name', 'quotation', 'uploaded_by', 'uploaded_at')
    readonly_fields = ('file', 'original_name', 'uploaded_by', 'uploaded_at')
