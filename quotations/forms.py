from django import forms
from django.core.validators import FileExtensionValidator
from django.forms import BaseInlineFormSet, inlineformset_factory

from purchase_requests.forms import (
    ALLOWED_ATTACHMENT_EXTENSIONS,
    validate_attachment_size,
)
from purchase_requests.models import PurchaseRequestItem
from suppliers.models import Supplier

from .models import Quotation, QuotationItem


class QuotationForm(forms.ModelForm):
    document = forms.FileField(
        required=False,
        validators=[
            FileExtensionValidator(
                allowed_extensions=ALLOWED_ATTACHMENT_EXTENSIONS,
            ),
            validate_attachment_size,
        ],
        help_text='Optional supplier quotation file; allowed documents and images up to 10 MB.',
    )

    class Meta:
        model = Quotation
        fields = (
            'supplier',
            'quotation_number',
            'currency',
            'valid_until',
            'delivery_days',
            'payment_terms',
            'warranty',
            'tax_amount',
            'discount_amount',
        )
        widgets = {
            'valid_until': forms.DateInput(attrs={'type': 'date'}),
            'delivery_days': forms.NumberInput(attrs={'min': '0'}),
            'payment_terms': forms.Textarea(attrs={'rows': 3}),
            'warranty': forms.Textarea(attrs={'rows': 3}),
            'tax_amount': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
            'discount_amount': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
        }

    def __init__(self, *args, purchase_request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields((
            'supplier',
            'quotation_number',
            'currency',
            'valid_until',
            'delivery_days',
            'tax_amount',
            'discount_amount',
            'payment_terms',
            'warranty',
            'document',
        ))
        self.fields['supplier'].queryset = Supplier.objects.filter(is_active=True)
        if purchase_request:
            self.fields['currency'].initial = purchase_request.currency


class RequestItemChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, item):
        return f'{item.description} — {item.quantity} {item.unit}'


class QuotationItemForm(forms.ModelForm):
    purchase_request_item = RequestItemChoiceField(
        queryset=PurchaseRequestItem.objects.none(),
        label='Requested item',
    )

    class Meta:
        model = QuotationItem
        fields = ('purchase_request_item', 'unit_price')
        widgets = {
            'unit_price': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
        }


class BaseQuotationItemFormSet(BaseInlineFormSet):
    def __init__(self, *args, request_items=None, **kwargs):
        self.request_items = request_items or PurchaseRequestItem.objects.none()
        super().__init__(*args, **kwargs)
        for form in self.forms:
            form.fields['purchase_request_item'].queryset = self.request_items

    def clean(self):
        super().clean()
        selected_items = [
            form.cleaned_data['purchase_request_item']
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get('DELETE')
            and form.cleaned_data.get('purchase_request_item')
        ]
        if len(selected_items) != len(set(selected_items)):
            raise forms.ValidationError(
                'Each requested item can only be quoted once.',
            )


QuotationItemFormSet = inlineformset_factory(
    Quotation,
    QuotationItem,
    form=QuotationItemForm,
    formset=BaseQuotationItemFormSet,
    extra=0,
    min_num=1,
    validate_min=True,
    can_delete=True,
)
