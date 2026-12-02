from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from core.models import Department


class PurchaseRequest(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        SUBMITTED = 'submitted', 'Submitted'
        UNDER_REVIEW = 'under_review', 'Under Review'
        QUOTATION_COLLECTION = 'quotation_collection', 'Quotation Collection'
        COMPARISON_READY = 'comparison_ready', 'Comparison Ready'
        PENDING_APPROVAL = 'pending_approval', 'Pending Approval'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        RETURNED = 'returned', 'Returned'
        ORDERED = 'ordered_or_contracted', 'Ordered or Contracted'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    title = models.CharField(max_length=180)
    purpose = models.TextField()
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name='purchase_requests',
    )
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='purchase_requests',
    )
    required_date = models.DateField()
    currency = models.CharField(
        max_length=3,
        default='BDT',
        validators=[
            RegexValidator(
                regex=r'^[A-Z]{3}$',
                message='Enter a 3-letter uppercase currency code.',
            ),
        ],
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.request_number} - {self.title}'

    @property
    def request_number(self):
        if not self.pk:
            return 'New request'
        return f'PR-{self.created_at:%Y}-{self.pk:04d}'

    @property
    def estimated_total(self):
        return sum(
            (item.estimated_total for item in self.items.all()),
            Decimal('0.00'),
        )


class PurchaseRequestItem(models.Model):
    purchase_request = models.ForeignKey(
        PurchaseRequest,
        on_delete=models.CASCADE,
        related_name='items',
    )
    description = models.CharField(max_length=180)
    specification = models.TextField(blank=True)
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    unit = models.CharField(max_length=40)
    required_date = models.DateField()
    unit_estimate = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal('0.00'))],
    )

    class Meta:
        ordering = ['pk']

    @property
    def estimated_total(self):
        if self.unit_estimate is None:
            return Decimal('0.00')
        return self.quantity * self.unit_estimate

    def __str__(self):
        return self.description


class Attachment(models.Model):
    purchase_request = models.ForeignKey(
        PurchaseRequest,
        on_delete=models.CASCADE,
        related_name='attachments',
    )
    file = models.FileField(upload_to='procura/requests/%Y/%m/')
    original_name = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='procurement_attachments',
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['uploaded_at']

    def __str__(self):
        return self.original_name
