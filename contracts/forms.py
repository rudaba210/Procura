from django import forms
from django.core.validators import FileExtensionValidator

from purchase_requests.forms import (
    ALLOWED_ATTACHMENT_EXTENSIONS,
    validate_attachment_size,
)

from .models import Contract


class ContractForm(forms.ModelForm):
    document = forms.FileField(
        required=False,
        validators=[
            FileExtensionValidator(
                allowed_extensions=ALLOWED_ATTACHMENT_EXTENSIONS,
            ),
            validate_attachment_size,
        ],
        help_text='Optional signed agreement or purchase order; up to 10 MB.',
    )

    class Meta:
        model = Contract
        fields = (
            'reference_type',
            'reference_number',
            'contract_value',
            'currency',
            'start_date',
            'end_date',
            'notes',
        )
        widgets = {
            'contract_value': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'currency': forms.TextInput(attrs={'maxlength': '3', 'autocomplete': 'off'}),
        }

    def __init__(self, *args, recommended_quotation=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields((
            'reference_type',
            'reference_number',
            'contract_value',
            'currency',
            'start_date',
            'end_date',
            'notes',
            'document',
        ))
        if recommended_quotation:
            self.fields['contract_value'].initial = recommended_quotation.total_amount
            self.fields['currency'].initial = recommended_quotation.currency

