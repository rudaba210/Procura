from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from purchase_requests.models import PurchaseRequest, PurchaseRequestItem
from suppliers.models import Supplier


class Quotation(models.Model):
    purchase_request = models.ForeignKey(
        PurchaseRequest,
        on_delete=models.PROTECT,
        related_name='quotations',
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='quotations',
    )
    quotation_number = models.CharField(max_length=100)
    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r'^[A-Z]{3}$',
                message='Enter a 3-letter uppercase currency code.',
            ),
        ],
    )
    valid_until = models.DateField()
    delivery_days = models.PositiveIntegerField(blank=True, null=True)
    payment_terms = models.TextField(blank=True)
    warranty = models.TextField(blank=True)
    tax_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_quotations',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=('supplier', 'quotation_number'),
                name='unique_supplier_quotation_number',
            ),
        ]

    def __str__(self):
        return f'{self.supplier}: {self.quotation_number}'

    @property
    def subtotal(self):
        return sum(
            (item.line_total for item in self.items.all()),
            Decimal('0.00'),
        )

    @property
    def total_amount(self):
        return self.subtotal + self.tax_amount - self.discount_amount


class QuotationItem(models.Model):
    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.CASCADE,
        related_name='items',
    )
    purchase_request_item = models.ForeignKey(
        PurchaseRequestItem,
        on_delete=models.PROTECT,
        related_name='quotation_items',
    )
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )

    class Meta:
        ordering = ['pk']
        constraints = [
            models.UniqueConstraint(
                fields=('quotation', 'purchase_request_item'),
                name='unique_request_item_per_quotation',
            ),
        ]

    def clean(self):
        if (
            self.quotation_id
            and self.purchase_request_item_id
            and self.quotation.purchase_request_id
            != self.purchase_request_item.purchase_request_id
        ):
            raise ValidationError(
                'Quotation items must belong to the quotation request.',
            )

    @property
    def line_total(self):
        return self.purchase_request_item.quantity * self.unit_price

    def __str__(self):
        return self.purchase_request_item.description


class QuotationAttachment(models.Model):
    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.CASCADE,
        related_name='attachments',
    )
    file = models.FileField(upload_to='procura/quotations/%Y/%m/')
    original_name = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='quotation_attachments',
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['uploaded_at']

    def __str__(self):
        return self.original_name
