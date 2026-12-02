from django import forms
from django.contrib.auth import get_user_model

from quotations.models import Quotation

from .models import Approval


class ApprovalAssignmentForm(forms.ModelForm):
    class Meta:
        model = Approval
        fields = (
            'approver',
            'recommended_quotation',
            'recommendation_reason',
        )
        widgets = {
            'recommendation_reason': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, purchase_request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.purchase_request = purchase_request
        User = get_user_model()
        self.fields['approver'].queryset = User.objects.filter(
            is_active=True,
            groups__name='Approver',
        ).distinct()
        self.fields['recommended_quotation'].queryset = Quotation.objects.none()
        if purchase_request:
            self.fields['recommended_quotation'].queryset = (
                Quotation.objects.filter(purchase_request=purchase_request)
                .select_related('supplier')
            )

    def clean_recommended_quotation(self):
        quotation = self.cleaned_data['recommended_quotation']
        purchase_request = self.purchase_request
        if purchase_request and quotation.purchase_request_id != purchase_request.pk:
            raise forms.ValidationError(
                'Choose a quotation belonging to this purchase request.',
            )
        return quotation


class ApprovalDecisionForm(forms.Form):
    comment = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'rows': 4,
            'placeholder': 'Add a comment. Required when rejecting or returning.',
        }),
    )

    def clean(self):
        cleaned_data = super().clean()
        decision = self.data.get('decision')
        comment = (cleaned_data.get('comment') or '').strip()
        if decision in (Approval.Decision.REJECTED, Approval.Decision.RETURNED) and not comment:
            self.add_error('comment', 'A comment is required to reject or return a request.')
        return cleaned_data
