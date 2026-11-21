import hashlib
import hmac
import secrets
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404

from rest_framework import generics, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import BasePermission, SAFE_METHODS
from rest_framework.throttling import ScopedRateThrottle

from .models import Product, Category, Order, OrderItem, ProductPhoto

from .serializers import (
    ProductSerializer,
    ProductPhotoSerializer,
    CategorySerializer,
    OrderSerializer,
)


# ============================================================
# PERMISSIONS
# ============================================================

class IsAdminOrReadOnly(BasePermission):
    """
    Tout le monde peut consulter le catalogue.
    Seul un membre du personnel autorisé peut le modifier.
    """

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True

        return (
            request.user
            and request.user.is_authenticated
            and request.user.is_staff
        )


# ============================================================
# PRODUITS
# ============================================================

class ProductListCreateView(generics.ListCreateAPIView):
    serializer_class = ProductSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        queryset = Product.objects.filter(
            status=Product.Status.AVAILABLE
        )

        category = self.request.query_params.get("category")
        search = self.request.query_params.get("search")
        ordering = self.request.query_params.get("ordering")

        if category:
            queryset = queryset.filter(category_id=category)

        if search:
            queryset = queryset.filter(
                name__icontains=search
            ) | queryset.filter(
                brand__icontains=search
            )

        allowed_ordering = {
            "price",
            "-price",
            "created_at",
            "-created_at",
        }

        if ordering in allowed_ordering:
            queryset = queryset.order_by(ordering)
        else:
            queryset = queryset.order_by("-created_at")

        return queryset


class ProductDetailView(generics.RetrieveAPIView):
    serializer_class = ProductSerializer

    def get_queryset(self):
        return Product.objects.filter(
            status=Product.Status.AVAILABLE
        )


# ============================================================
# CATÉGORIES
# ============================================================

class CategoryListCreateView(generics.ListCreateAPIView):
    queryset = Category.objects.all().order_by("name")
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrReadOnly]


# ============================================================
# PHOTOS DES PRODUITS
# ============================================================

class ProductPhotoListCreateView(generics.ListCreateAPIView):
    serializer_class = ProductPhotoSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        return ProductPhoto.objects.filter(
            product_id=self.kwargs["pk"]
        ).order_by("position")

    def perform_create(self, serializer):
        product = get_object_or_404(
            Product,
            pk=self.kwargs["pk"],
        )

        if "position" not in serializer.validated_data:
            last_position = (
                ProductPhoto.objects
                .filter(product=product)
                .order_by("-position")
                .values_list("position", flat=True)
                .first()
            ) or 0

            serializer.save(
                product=product,
                position=last_position + 1,
            )
        else:
            serializer.save(product=product)


class ProductPhotoDeleteView(generics.DestroyAPIView):
    serializer_class = ProductPhotoSerializer
    permission_classes = [IsAdminOrReadOnly]
    lookup_url_kwarg = "photo_id"

    def get_queryset(self):
        return ProductPhoto.objects.filter(
            product_id=self.kwargs["pk"]
        )

    def perform_destroy(self, instance):
        image = instance.image
        instance.delete()

        if image:
            image.delete(save=False)


# ============================================================
# CRÉATION DE COMMANDE
# ============================================================

class OrderCreateView(generics.CreateAPIView):
    serializer_class = OrderSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "order_create"

    def create(self, request, *args, **kwargs):
        self.payment_submission_token = None

        response = super().create(request, *args, **kwargs)

        if self.payment_submission_token:
            response.data["payment_submission_token"] = (
                self.payment_submission_token
            )

        return response

    @transaction.atomic
    def perform_create(self, serializer):
        items_data = serializer.validated_data.pop("items")

        if not items_data:
            raise ValidationError({
                "items": "La commande doit contenir au moins un produit."
            })

        product_ids = [
            item["product"].id
            for item in items_data
        ]

        if len(product_ids) != len(set(product_ids)):
            raise ValidationError({
                "items": (
                    "Un même produit ne peut apparaître qu'une seule fois "
                    "dans la commande."
                )
            })

        total = Decimal("0.00")
        order_items = []

        for item_data in items_data:
            product = item_data["product"]
            quantity = item_data["quantity"]

            if quantity != 1:
                raise ValidationError({
                    "items": (
                        f"Le produit « {product.name} » est une pièce unique "
                        "et ne peut être commandé qu'en un seul exemplaire."
                    )
                })

            updated = Product.objects.filter(
                pk=product.pk,
                status=Product.Status.AVAILABLE,
            ).update(
                status=Product.Status.RESERVED
            )

            if updated != 1:
                raise ValidationError({
                    "items": (
                        f"Le produit « {product.name} » n'est plus disponible."
                    )
                })

            price = product.price
            total += price * quantity

            order_items.append({
                "product": product,
                "quantity": quantity,
                "price": price,
            })

        payment_method = serializer.validated_data.get(
            "payment_method",
            Order.PaymentMethod.CASH_ON_DELIVERY,
        )

        token_hash = ""

        if payment_method in (
            Order.PaymentMethod.ORANGE_MONEY,
            Order.PaymentMethod.MTN_MOMO,
        ):
            self.payment_submission_token = secrets.token_urlsafe(32)

            token_hash = hashlib.sha256(
                self.payment_submission_token.encode("utf-8")
            ).hexdigest()

        order = serializer.save(
            total=total,
            payment_submission_token_hash=token_hash,
        )

        OrderItem.objects.bulk_create([
            OrderItem(
                order=order,
                product=item["product"],
                quantity=item["quantity"],
                price=item["price"],
            )
            for item in order_items
        ])


# ============================================================
# INSTRUCTIONS DE PAIEMENT
# ============================================================

class PaymentInstructionsView(APIView):

    def get(self, request):
        orange_configured = bool(
            settings.ORANGE_MONEY_NUMBER
            and settings.ORANGE_MONEY_NAME
        )

        mtn_configured = bool(
            settings.MTN_MOMO_NUMBER
            and settings.MTN_MOMO_NAME
        )

        response_data = {
            "orange_money": {
                "available": orange_configured,
            },
            "mtn_momo": {
                "available": mtn_configured,
            },
            "cash_on_delivery": {
                "available": True,
            },
        }

        if orange_configured:
            response_data["orange_money"].update({
                "number": settings.ORANGE_MONEY_NUMBER,
                "name": settings.ORANGE_MONEY_NAME,
            })

        if mtn_configured:
            response_data["mtn_momo"].update({
                "number": settings.MTN_MOMO_NUMBER,
                "name": settings.MTN_MOMO_NAME,
            })

        return Response(response_data)


# ============================================================
# SOUMISSION DE LA RÉFÉRENCE MOBILE MONEY
# ============================================================

class PaymentReferenceSubmitView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "payment_reference"

    @transaction.atomic
    def post(self, request, pk):
        order = get_object_or_404(
            Order.objects.select_for_update(),
            pk=pk,
        )

        if order.payment_method not in (
            Order.PaymentMethod.ORANGE_MONEY,
            Order.PaymentMethod.MTN_MOMO,
        ):
            return Response(
                {"detail": "Cette commande n'utilise pas Mobile Money."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if order.payment_status == Order.PaymentStatus.PAID:
            return Response(
                {"detail": "Cette commande est déjà marquée comme payée."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if order.status == Order.Status.CANCELLED:
            return Response(
                {"detail": "Cette commande a été annulée."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        token = request.data.get("token")

        if not isinstance(token, str) or not token:
            return Response(
                {"detail": "Le token de confirmation est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        token_hash = hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

        if (
            not order.payment_submission_token_hash
            or not hmac.compare_digest(
                token_hash,
                order.payment_submission_token_hash,
            )
        ):
            return Response(
                {"detail": "Token invalide."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = PaymentReferenceInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        order.payment_phone = serializer.validated_data["payment_phone"]
        order.payment_reference = serializer.validated_data["payment_reference"]

        order.payment_submission_token_hash = ""

        order.save(
            update_fields=(
                "payment_phone",
                "payment_reference",
                "payment_submission_token_hash",
            )
        )

        return Response(
            {
                "detail": (
                    "Informations transmises. "
                    "Le vendeur doit vérifier le transfert."
                ),
                "order_id": order.id,
                "payment_status": order.payment_status,
            },
            status=status.HTTP_200_OK,
        )


class PaymentReferenceInputSerializer(serializers.Serializer):
    payment_phone = serializers.CharField(
        max_length=30,
        allow_blank=False,
        trim_whitespace=True,
    )

    payment_reference = serializers.CharField(
        max_length=100,
        allow_blank=False,
        trim_whitespace=True,
    )
