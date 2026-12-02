from django.contrib import admin
from .models import Supplier


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'contact_person', 'contact_email', 'phone', 'is_active')
    list_filter = ('is_active', 'categories')
    search_fields = ('name', 'contact_person', 'contact_email', 'phone')
    filter_horizontal = ('categories',)
