from django.urls import path

from .views import (
    ProductListCreateView,
    ProductDetailView,
    ProductPhotoListCreateView,
    ProductPhotoDeleteView,
    CategoryListCreateView,
    OrderCreateView,
    PaymentInstructionsView,
    PaymentReferenceSubmitView,
)


urlpatterns = [
    path(
        'products/',
        ProductListCreateView.as_view(),
        name='product-list'
    ),

    path(
        'products/<int:pk>/',
        ProductDetailView.as_view(),
        name='product-detail'
    ),

    path(
        'products/<int:pk>/photos/',
        ProductPhotoListCreateView.as_view(),
        name='product-photo-list-create'
    ),

    path(
        'products/<int:pk>/photos/<int:photo_id>/',
        ProductPhotoDeleteView.as_view(),
        name='product-photo-delete'
    ),

    path(
        'categories/',
        CategoryListCreateView.as_view(),
        name='category-list'
    ),

    path(
        'orders/',
        OrderCreateView.as_view(),
        name='order-create'
    ),

    path(
        'orders/<int:pk>/payment-reference/',
        PaymentReferenceSubmitView.as_view(),
        name='payment-reference-submit'
    ),

    path(
        'payment-instructions/',
        PaymentInstructionsView.as_view(),
        name='payment-instructions'
    ),
]
