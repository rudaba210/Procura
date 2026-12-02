from django.contrib import admin
from .models import Attachment, PurchaseRequest, PurchaseRequestItem


class PurchaseRequestItemInline(admin.TabularInline):
    model = PurchaseRequestItem
    extra = 0


@admin.register(PurchaseRequest)
class PurchaseRequestAdmin(admin.ModelAdmin):
    list_display = (
        'request_number',
        'title',
        'department',
        'requester',
        'status',
        'required_date',
    )
    list_filter = ('status', 'department')
    search_fields = ('title', 'purpose', 'requester__username')
    inlines = (PurchaseRequestItemInline,)


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ('original_name', 'purchase_request', 'uploaded_by', 'uploaded_at')
    search_fields = ('original_name', 'purchase_request__title')
    readonly_fields = ('file', 'original_name', 'uploaded_by', 'uploaded_at')
