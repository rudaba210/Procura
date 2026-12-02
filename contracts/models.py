from decimal import Decimal
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

from purchase_requests.models import PurchaseRequest
from quotations.models import Quotation
from suppliers.models import Supplier


class Contract(models.Model):
    class ReferenceType(models.TextChoices):
        CONTRACT = 'contract', 'Contract'
        PURCHASE_ORDER = 'purchase_order', 'Purchase order'
        WORK_ORDER = 'work_order', 'Work order'
        OTHER = 'other', 'Other'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        CLOSED = 'closed', 'Closed'
        CANCELLED = 'cancelled', 'Cancelled'

    purchase_request = models.OneToOneField(
        PurchaseRequest,
        on_delete=models.PROTECT,
        related_name='contract',
    )
    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.PROTECT,
        related_name='contracts',
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='contracts',
    )
    reference_type = models.CharField(
        max_length=20,
        choices=ReferenceType.choices,
    )
    reference_number = models.CharField(max_length=100, unique=True)
    contract_value = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r'^[A-Z]{3}$',
                message='Enter a 3-letter uppercase currency code.',
            ),
        ],
    )
    start_date = models.DateField()
    end_date = models.DateField(blank=True, null=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_contracts',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({
                'end_date': 'End date cannot be earlier than the start date.',
            })
        if (
            self.purchase_request_id
            and self.quotation_id
            and self.quotation.purchase_request_id != self.purchase_request_id
        ):
            raise ValidationError(
                'The selected quotation must belong to this purchase request.',
            )
        if (
            self.quotation_id
            and self.supplier_id
            and self.quotation.supplier_id != self.supplier_id
        ):
            raise ValidationError(
                'The supplier must match the selected quotation.',
            )

    @property
    def effective_status(self):
        if (
            self.status == self.Status.ACTIVE
            and self.end_date
            and self.end_date < timezone.localdate()
        ):
            return 'expired'
        return self.status

    @property
    def is_expiring_soon(self):
        today = timezone.localdate()
        return (
            self.status == self.Status.ACTIVE
            and self.end_date is not None
            and today <= self.end_date <= today + timedelta(days=30)
        )

    @property
    def expiry_status_label(self):
        if self.effective_status == 'expired':
            return 'Expired'
        if self.is_expiring_soon:
            return 'Expiring soon'
        return self.get_status_display()

    def __str__(self):
        return f'{self.reference_number} · {self.supplier.name}'


class ContractAttachment(models.Model):
    contract = models.ForeignKey(
        Contract,
        on_delete=models.CASCADE,
        related_name='attachments',
    )
    file = models.FileField(upload_to='procura/contracts/%Y/%m/')
    original_name = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='contract_attachments',
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['uploaded_at']

    def __str__(self):
        return self.original_name
