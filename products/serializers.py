from rest_framework import serializers

from .models import Product, Category, Order, OrderItem, ProductPhoto

class ProductPhotoSerializer(serializers.ModelSerializer):
    position = serializers.IntegerField(
        required=False,
        min_value=1,
    )

    class Meta:
        model = ProductPhoto
        fields = (
            "id",
            "image",
            "position",
        )

class ProductSerializer(serializers.ModelSerializer):
    photos = ProductPhotoSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = "__all__"
        extra_kwargs = {
            "purchase_cost": {
                "write_only": True,
            }
        }


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = "__all__"


class OrderItemSerializer(serializers.ModelSerializer):
    quantity = serializers.IntegerField(min_value=1)

    class Meta:
        model = OrderItem
        fields = (
            "product",
            "quantity",
            "price",
        )
        read_only_fields = ("price",)


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, allow_empty=False)

    class Meta:
        model = Order
        fields = (
            "id",
            "customer_name",
            "customer_phone",
            "customer_address",
            "payment_method",
            "payment_status",
            "payment_phone",
            "payment_reference",
            "total",
            "status",
            "created_at",
            "items",
        )
        read_only_fields = (
            "id",
            "payment_status",
            "payment_phone",
            "payment_reference",
            "total",
            "status",
            "created_at",
        )

    def validate_customer_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Le nom du client est obligatoire."
            )

        return value

    def validate_customer_phone(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Le numéro de téléphone est obligatoire."
            )

        return value

    def validate_customer_address(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "L'adresse du client est obligatoire."
            )

        return value

    def validate_items(self, items):
        product_ids = [
            item["product"].id
            for item in items
        ]

        if len(product_ids) != len(set(product_ids)):
            raise serializers.ValidationError(
                "Un même produit ne peut apparaître qu'une seule fois "
                "dans la commande."
            )

        for item in items:
            product = item["product"]

            if item["quantity"] != 1:
                raise serializers.ValidationError(
                    f"Le produit « {product.name} » est une pièce unique. "
                    "Sa quantité doit être égale à 1."
                )

            if product.status != Product.Status.AVAILABLE:
                raise serializers.ValidationError(
                    f"Le produit « {product.name} » n'est plus disponible."
                )

        return items


class PaymentReferenceSerializer(serializers.Serializer):
    payment_phone = serializers.CharField(
        max_length=30,
        trim_whitespace=True,
    )
    payment_reference = serializers.CharField(
        max_length=100,
        trim_whitespace=True,
    )

    def validate_payment_phone(self, value):
        if not value:
            raise serializers.ValidationError(
                "Le numéro de paiement est requis."
            )
        return value

    def validate_payment_reference(self, value):
        if not value:
            raise serializers.ValidationError(
                "La référence de paiement est requise."
            )
        return value
