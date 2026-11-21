from decimal import Decimal

from django.core.cache import cache

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Category, Product, Order


class OrderSecurityTests(APITestCase):

    def setUp(self):
        # Isoler les compteurs de limitation entre les tests
        cache.clear()

        self.category = Category.objects.create(
            name="Catégorie test sécurité"
        )

        self.product = Product.objects.create(
            name="Produit test commande",
            category=self.category,
            price=Decimal("5000.00"),
            size="M",
            condition="Bon état",
        )

        self.order_url = "/api/orders/"

        self.order_data = {
            "customer_name": "Client Test",
            "customer_phone": "690000000",
            "customer_address": "Yaoundé",
            "payment_method": "orange_money",
            "items": [
                {
                    "product": self.product.id,
                    "quantity": 1,
                }
            ],
        }

    def test_order_total_is_calculated_by_server(self):
        """Le client ne peut pas imposer le prix ou le total."""
        data = {
            **self.order_data,
            "total": "1.00",
            "items": [
                {
                    "product": self.product.id,
                    "quantity": 1,
                    "price": "1.00",
                }
            ],
        }

        response = self.client.post(
            self.order_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        order = Order.objects.get(pk=response.data["id"])

        self.assertEqual(order.total, Decimal("5000.00"))
        self.assertEqual(
            order.items.get().price,
            Decimal("5000.00"),
        )

        self.product.refresh_from_db()
        self.assertEqual(
            self.product.status,
            Product.Status.RESERVED,
        )

    def test_mobile_money_order_returns_submission_token(self):
        """Une commande Mobile Money reçoit un token à usage unique."""
        response = self.client.post(
            self.order_url,
            self.order_data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        token = response.data.get("payment_submission_token")
        self.assertTrue(token)

        order = Order.objects.get(pk=response.data["id"])

        self.assertTrue(order.payment_submission_token_hash)
        self.assertNotEqual(
            order.payment_submission_token_hash,
            token,
        )

    def test_invalid_payment_token_is_rejected(self):
        """Un token inventé ne permet pas d'envoyer les références."""
        order = Order.objects.create(
            customer_name="Client Test",
            customer_phone="690000000",
            customer_address="Yaoundé",
            payment_method=Order.PaymentMethod.ORANGE_MONEY,
            total=Decimal("5000.00"),
            payment_submission_token_hash="hash_valide_different",
        )

        response = self.client.post(
            f"/api/orders/{order.id}/payment-reference/",
            {
                "payment_phone": "690000000",
                "payment_reference": "FAUSSE-REF",
                "token": "token-invalide",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        order.refresh_from_db()
        self.assertEqual(order.payment_reference, "")
        self.assertEqual(order.payment_phone, "")

    def test_payment_token_cannot_be_used_twice(self):
        """Après une soumission acceptée, le token est invalidé."""
        create_response = self.client.post(
            self.order_url,
            self.order_data,
            format="json",
        )

        self.assertEqual(
            create_response.status_code,
            status.HTTP_201_CREATED,
        )

        order_id = create_response.data["id"]
        token = create_response.data["payment_submission_token"]

        payment_data = {
            "payment_phone": "690000000",
            "payment_reference": "TEST-REF-UNIQUE",
            "token": token,
        }

        first_response = self.client.post(
            f"/api/orders/{order_id}/payment-reference/",
            payment_data,
            format="json",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK,
        )

        second_response = self.client.post(
            f"/api/orders/{order_id}/payment-reference/",
            payment_data,
            format="json",
        )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_order_rejects_reserved_or_sold_product(self):
        """Un produit réservé ou vendu ne peut pas être commandé."""
        for unavailable_status in (
            Product.Status.RESERVED,
            Product.Status.SOLD,
        ):
            with self.subTest(product_status=unavailable_status):
                self.product.status = unavailable_status
                self.product.save(update_fields=["status"])

                response = self.client.post(
                    self.order_url,
                    self.order_data,
                    format="json",
                )

                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
                self.assertEqual(Order.objects.count(), 0)

                self.product.refresh_from_db()
                self.assertEqual(
                    self.product.status,
                    unavailable_status,
                )

                self.product.status = Product.Status.AVAILABLE
                self.product.save(update_fields=["status"])

    def test_unavailable_item_does_not_reserve_another_product(self):
        """Une commande refusée ne doit pas réserver un autre produit."""
        second_product = Product.objects.create(
            name="Produit déjà réservé",
            category=self.category,
            price=Decimal("6000.00"),
            size="L",
            condition="Bon état",
            status=Product.Status.RESERVED,
        )

        data = {
            **self.order_data,
            "items": [
                {
                    "product": self.product.id,
                    "quantity": 1,
                },
                {
                    "product": second_product.id,
                    "quantity": 1,
                },
            ],
        }

        response = self.client.post(
            self.order_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(Order.objects.count(), 0)

        self.product.refresh_from_db()
        second_product.refresh_from_db()

        self.assertEqual(
            self.product.status,
            Product.Status.AVAILABLE,
        )
        self.assertEqual(
            second_product.status,
            Product.Status.RESERVED,
        )

    def test_order_creation_is_rate_limited(self):
        """La création de commandes est limitée à 20 requêtes par heure."""
        cache.clear()

        for i in range(20):
            self.client.post(
                self.order_url,
                self.order_data,
                format="json",
            )

        response = self.client.post(
            self.order_url,
            self.order_data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
        )

    def test_payment_reference_is_rate_limited(self):
        """La soumission des références est limitée à 10 requêtes par heure."""
        cache.clear()

        order = Order.objects.create(
            customer_name="Client Test",
            customer_phone="690000000",
            customer_address="Yaoundé",
            payment_method=Order.PaymentMethod.ORANGE_MONEY,
            total=Decimal("5000.00"),
            payment_submission_token_hash="hash_test",
        )

        payment_url = f"/api/orders/{order.id}/payment-reference/"

        payment_data = {
            "payment_phone": "690000000",
            "payment_reference": "TEST-REF",
            "token": "faux-token",
        }

        for i in range(10):
            self.client.post(
                payment_url,
                payment_data,
                format="json",
            )

        response = self.client.post(
            payment_url,
            payment_data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
        )
