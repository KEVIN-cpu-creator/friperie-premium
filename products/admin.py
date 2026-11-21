from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Product, Category, Order, OrderItem


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "description")
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "id", "name", "category", "brand", "price", "size",
        "condition", "status", "created_at",
    )
    list_filter = ("category", "status", "condition")
    search_fields = ("name", "brand", "category__name")
    ordering = ("-created_at",)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = ("product", "quantity", "price")
    readonly_fields = ("product", "quantity", "price")


class OrderAdminForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = "__all__"
        exclude = ("payment_submission_token_hash",)

    allowed_transitions = {
        "pending": ("confirmed", "cancelled"),
        "confirmed": ("preparing", "cancelled"),
        "preparing": ("shipped", "cancelled"),
        "shipped": ("delivered",),
        "delivered": (),
        "cancelled": (),
    }

    def clean(self):
        cleaned_data = super().clean()

        payment_method = cleaned_data.get("payment_method")
        payment_status = cleaned_data.get("payment_status")
        payment_phone = cleaned_data.get("payment_phone")
        payment_reference = cleaned_data.get("payment_reference")
        new_status = cleaned_data.get("status")

        if (
            payment_method != Order.PaymentMethod.CASH_ON_DELIVERY
            and payment_status == Order.PaymentStatus.PAID
        ):
            if not payment_phone or not payment_reference:
                raise ValidationError(
                    "Pour enregistrer un paiement Mobile Money comme payé, "
                    "le numéro et la référence sont obligatoires."
                )

        if (
            new_status == Order.Status.CONFIRMED
            and payment_method != Order.PaymentMethod.CASH_ON_DELIVERY
            and payment_status != Order.PaymentStatus.PAID
        ):
            raise ValidationError(
                "La commande Mobile Money ne peut pas être confirmée "
                "tant que son paiement n'est pas marqué comme payé."
            )

        if self.instance and self.instance.pk and new_status:
            old_status = (
                Order.objects.filter(pk=self.instance.pk)
                .values_list("status", flat=True)
                .first()
            )

            if old_status and old_status != new_status:
                allowed = self.allowed_transitions.get(old_status, ())

                if new_status not in allowed:
                    raise ValidationError(
                        f"Transition interdite : {old_status} vers "
                        f"{new_status}."
                    )

        return cleaned_data


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    form = OrderAdminForm

    readonly_fields = ("total", "created_at")
    
    list_display = (
        "id", "customer_name", "customer_phone", "total",
        "payment_method", "payment_status", "status", "created_at",
    )
    list_filter = (
        "status", "payment_method", "payment_status", "created_at",
    )
    search_fields = (
        "customer_name", "customer_phone", "payment_reference",
    )
    ordering = ("-created_at",)
    list_display_links = ("customer_name",)
    inlines = (OrderItemInline,)

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        old_status = None

        if change:
            old_order = Order.objects.select_for_update().get(pk=obj.pk)
            old_status = old_order.status

        super().save_model(request, obj, form, change)

        if (
            obj.status == Order.Status.DELIVERED
            and old_status != Order.Status.DELIVERED
        ):
            items = OrderItem.objects.filter(order=obj).select_related(
                "product"
            )

            for item in items:
                Product.objects.filter(
                    pk=item.product_id,
                    status=Product.Status.RESERVED,
                ).update(status=Product.Status.SOLD)

        if (
            obj.status == Order.Status.CANCELLED
            and old_status != Order.Status.CANCELLED
        ):
            items = OrderItem.objects.filter(order=obj).select_related(
                "product"
            )

            for item in items:
                product = item.product

                if product.status != Product.Status.RESERVED:
                    continue

                other_active_order_exists = (
                    OrderItem.objects.filter(product_id=product.pk)
                    .exclude(order_id=obj.pk)
                    .exclude(order__status=Order.Status.CANCELLED)
                    .exists()
                )

                if not other_active_order_exists:
                    Product.objects.filter(
                        pk=product.pk,
                        status=Product.Status.RESERVED,
                    ).update(status=Product.Status.AVAILABLE)


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "product", "quantity", "price")
    list_filter = ("order__status",)
    search_fields = ("order__customer_name", "product__name")

    readonly_fields = (
        "order",
        "product",
        "quantity",
        "price",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
