from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from purchase_requests.models import PurchaseRequest
from quotations.models import Quotation


class Approval(models.Model):
    class Decision(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        RETURNED = 'returned', 'Returned'

    purchase_request = models.ForeignKey(
        PurchaseRequest,
        on_delete=models.PROTECT,
        related_name='approvals',
    )
    round_number = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='approval_tasks',
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='assigned_approvals',
    )
    recommended_quotation = models.ForeignKey(
        Quotation,
        on_delete=models.PROTECT,
        related_name='approvals',
    )
    recommendation_reason = models.TextField()
    decision = models.CharField(
        max_length=16,
        choices=Decision.choices,
        default=Decision.PENDING,
    )
    comment = models.TextField(blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-assigned_at']
        constraints = [
            models.UniqueConstraint(
                fields=('purchase_request', 'round_number'),
                name='unique_approval_round_per_request',
            ),
        ]

    def clean(self):
        if (
            self.purchase_request_id
            and self.recommended_quotation_id
            and self.recommended_quotation.purchase_request_id
            != self.purchase_request_id
        ):
            raise ValidationError(
                'The recommended quotation must belong to this request.',
            )

    def __str__(self):
        return f'{self.purchase_request.request_number} approval round {self.round_number}'
