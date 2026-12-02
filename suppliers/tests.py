from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase

from core.models import Category
from .models import Supplier


class SupplierViewsTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.procurement_user = user_model.objects.create_user(
            username='procurement',
            password='test-password-123',
        )
        self.procurement_user.groups.add(
            Group.objects.get(name='Procurement Officer'),
        )
        self.requester = user_model.objects.create_user(
            username='requester',
            password='test-password-123',
        )
        self.supplier = Supplier.objects.create(
            name='Northwind Supplies',
            contact_email='sales@example.com',
        )

    def test_supplier_list_requires_login(self):
        response = self.client.get('/suppliers/')

        self.assertRedirects(
            response,
            '/accounts/login/?next=/suppliers/',
        )

    def test_procurement_user_can_create_supplier_with_category(self):
        category = Category.objects.create(name='Office supplies')
        self.client.force_login(self.procurement_user)

        response = self.client.post('/suppliers/new/', {
            'name': 'Paper Co',
            'contact_person': 'Sam',
            'contact_email': 'sam@example.com',
            'phone': '123456',
            'address': '',
            'categories': [category.pk],
            'notes': '',
        })

        supplier = Supplier.objects.get(name='Paper Co')
        self.assertRedirects(response, f'/suppliers/{supplier.pk}/')
        self.assertEqual(list(supplier.categories.all()), [category])

    def test_requester_cannot_create_or_deactivate_supplier(self):
        self.client.force_login(self.requester)

        create_response = self.client.get('/suppliers/new/')
        deactivate_response = self.client.post(
            f'/suppliers/{self.supplier.pk}/toggle-active/',
        )

        self.supplier.refresh_from_db()
        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(deactivate_response.status_code, 403)
        self.assertTrue(self.supplier.is_active)

    def test_procurement_user_can_deactivate_without_deleting(self):
        self.client.force_login(self.procurement_user)

        response = self.client.post(
            f'/suppliers/{self.supplier.pk}/toggle-active/',
        )

        self.supplier.refresh_from_db()
        self.assertRedirects(response, f'/suppliers/{self.supplier.pk}/')
        self.assertFalse(self.supplier.is_active)
        self.assertTrue(Supplier.objects.filter(pk=self.supplier.pk).exists())

    def test_supplier_list_is_paginated(self):
        Supplier.objects.bulk_create([
            Supplier(name=f'Supplier {number}')
            for number in range(11)
        ])
        self.client.force_login(self.procurement_user)

        first_page = self.client.get('/suppliers/')
        second_page = self.client.get('/suppliers/?page=2')

        self.assertEqual(len(first_page.context['suppliers']), 10)
        self.assertEqual(len(second_page.context['suppliers']), 2)
