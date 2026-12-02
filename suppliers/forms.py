from django import forms

from .models import Supplier


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = (
            'name',
            'contact_person',
            'contact_email',
            'phone',
            'address',
            'categories',
            'notes',
        )
        widgets = {
            'address': forms.Textarea(attrs={'rows': 3}),
            'categories': forms.CheckboxSelectMultiple,
            'notes': forms.Textarea(attrs={'rows': 3}),
        }
