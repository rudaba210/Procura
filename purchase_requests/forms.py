from django import forms
from django.core.validators import FileExtensionValidator
from django.db.models import Q
from django.forms import BaseInlineFormSet, inlineformset_factory

from .models import PurchaseRequest, PurchaseRequestItem


MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = (
    'pdf',
    'doc',
    'docx',
    'xls',
    'xlsx',
    'png',
    'jpg',
    'jpeg',
)


def validate_attachment_size(upload):
    if upload.size > MAX_ATTACHMENT_SIZE:
        raise forms.ValidationError('Each file must be 10 MB or smaller.')


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput(attrs={
        'accept': ','.join(
            f'.{extension}' for extension in ALLOWED_ATTACHMENT_EXTENSIONS
        ),
    })

    def clean(self, data, initial=None):
        if not data:
            return []
        files = data if isinstance(data, (list, tuple)) else [data]
        return [
            forms.FileField.clean(self, upload, initial)
            for upload in files
        ]


class PurchaseRequestForm(forms.ModelForm):
    attachments = MultipleFileField(
        required=False,
        validators=[
            FileExtensionValidator(
                allowed_extensions=ALLOWED_ATTACHMENT_EXTENSIONS,
            ),
            validate_attachment_size,
        ],
        help_text='PDF, Office documents, or images; up to 10 MB per file.',
    )

    class Meta:
        model = PurchaseRequest
        fields = ('title', 'department', 'required_date', 'purpose', 'currency')
        widgets = {
            'required_date': forms.DateInput(attrs={'type': 'date'}),
            'purpose': forms.Textarea(attrs={'rows': 4}),
            'currency': forms.TextInput(attrs={
                'maxlength': '3',
                'placeholder': 'BDT',
                'autocomplete': 'off',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields((
            'title',
            'department',
            'required_date',
            'purpose',
            'currency',
            'attachments',
        ))
        departments = self.fields['department'].queryset
        if self.instance.pk and self.instance.department_id:
            departments = departments.filter(
                Q(is_active=True) | Q(pk=self.instance.department_id),
            )
        else:
            departments = departments.filter(is_active=True)
        self.fields['department'].queryset = departments


class PurchaseRequestItemForm(forms.ModelForm):
    class Meta:
        model = PurchaseRequestItem
        fields = (
            'description',
            'quantity',
            'unit',
            'required_date',
            'unit_estimate',
            'specification',
        )
        widgets = {
            'quantity': forms.NumberInput(attrs={'min': '0.01', 'step': '0.01'}),
            'required_date': forms.DateInput(attrs={'type': 'date'}),
            'unit_estimate': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
            'specification': forms.Textarea(attrs={'rows': 2}),
        }


class BasePurchaseRequestItemFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        for form in self.forms:
            if (
                form.instance.pk
                and form.cleaned_data
                and form.has_changed()
                and form.instance.quotation_items.exists()
            ):
                form.add_error(
                    None,
                    'This item is included in a supplier quotation and cannot be changed or removed.',
                )


PurchaseRequestItemFormSet = inlineformset_factory(
    PurchaseRequest,
    PurchaseRequestItem,
    form=PurchaseRequestItemForm,
    formset=BasePurchaseRequestItemFormSet,
    extra=0,
    min_num=1,
    validate_min=True,
    can_delete=True,
)
