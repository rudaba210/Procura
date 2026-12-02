from django.contrib import admin
from .models import Category, Department


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'cost_center', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name', 'cost_center')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name',)
