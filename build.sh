#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate

python manage.py shell -c "from django.db import connection; print('DATABASE_VENDOR:', connection.vendor); assert connection.vendor == 'postgresql', 'La base Render doit être PostgreSQL'"

python manage.py shell -c "from django.core.management import call_command; from products.models import Category, Product, Order, OrderItem; vide = not any([Category.objects.exists(), Product.objects.exists(), Order.objects.exists(), OrderItem.objects.exists()]); vide and call_command('loaddata', 'products/fixtures/test_data.json')"
