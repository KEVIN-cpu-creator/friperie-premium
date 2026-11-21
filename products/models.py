from decimal import Decimal

from django.db import models
from django.core.validators import MinValueValidator
from django.db.models import Q


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Product(models.Model):

    class Status(models.TextChoices):
        AVAILABLE = "available", "Disponible"
        RESERVED = "reserved", "Réservé"
        SOLD = "sold", "Vendu"

    name = models.CharField(max_length=200)

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )

    brand = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    purchase_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    image = models.ImageField(
        upload_to="products/",
        blank=True,
        null=True,
    )

    size = models.CharField(max_length=50, blank=True)

    # Anciens champs conservés pour préserver les données
    shoulder_measurement = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )

    chest_measurement = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )

    length_measurement = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )

    measurements = models.JSONField(
        default=dict,
        blank=True,
    )

    condition = models.CharField(max_length=100, blank=True)

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.AVAILABLE,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=Decimal("0.01")),
                name="product_price_positive",
            ),
            models.CheckConstraint(
                condition=(
                    Q(shoulder_measurement__isnull=True)
                    | Q(shoulder_measurement__gte=0)
                ),
                name="product_shoulder_nonnegative",
            ),
            models.CheckConstraint(
                condition=(
                    Q(chest_measurement__isnull=True)
                    | Q(chest_measurement__gte=0)
                ),
                name="product_chest_nonnegative",
            ),
            models.CheckConstraint(
                condition=(
                    Q(length_measurement__isnull=True)
                    | Q(length_measurement__gte=0)
                ),
                name="product_length_nonnegative",
            ),
        ]

    def __str__(self):
        return self.name


class Order(models.Model):

    class PaymentMethod(models.TextChoices):
        ORANGE_MONEY = "orange_money", "Orange Money"
        MTN_MOMO = "mtn_momo", "MTN Mobile Money"
        CASH_ON_DELIVERY = "cash_on_delivery", "Paiement à la livraison"

    class PaymentStatus(models.TextChoices):
        PENDING = "pending", "En attente"
        PAID = "paid", "Payé"

    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        CONFIRMED = "confirmed", "Confirmée"
        PREPARING = "preparing", "En préparation"
        SHIPPED = "shipped", "Expédiée"
        DELIVERED = "delivered", "Livrée"
        CANCELLED = "cancelled", "Annulée"

    customer_name = models.CharField(max_length=150)
    customer_phone = models.CharField(max_length=30)
    customer_address = models.TextField()

    payment_method = models.CharField(
        max_length=30,
        choices=PaymentMethod.choices,
    )

    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
    )

    payment_phone = models.CharField(max_length=30, blank=True)
    payment_reference = models.CharField(max_length=100, blank=True)

    payment_submission_token_hash = models.CharField(
        max_length=64,
        blank=True,
        editable=False,
    )

    total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(total__gte=Decimal("0.01")),
                name="order_total_positive",
            ),
        ]

    def __str__(self):
        return f"Commande #{self.pk} - {self.customer_name}"


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="order_items",
    )

    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="orderitem_quantity_at_least_one",
            ),
            models.CheckConstraint(
                condition=Q(price__gte=Decimal("0.01")),
                name="orderitem_price_positive",
            ),
        ]

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"


class ProductPhoto(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="photos",
    )

    image = models.ImageField(
        upload_to="products/photos/",
    )

    position = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "position"],
                name="unique_product_photo_position",
            ),
        ]

    def __str__(self):
        return f"Photo {self.position} - {self.product.name}"
