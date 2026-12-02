from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Department


class DepartmentTests(TestCase):
    def test_departments_are_ordered_by_name(self):
        Department.objects.create(name='Operations')
        Department.objects.create(name='Accounts')

        self.assertEqual(
            list(Department.objects.values_list('name', flat=True)),
            ['Accounts', 'Operations'],
        )


class DashboardAccessTests(TestCase):
    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get('/')

        self.assertRedirects(response, '/accounts/login/?next=/')

    def test_authenticated_user_can_open_dashboard(self):
        user = get_user_model().objects.create_user(
            username='requester',
            password='test-password-123',
        )
        self.client.force_login(user)

        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Monitor procurement activities and pending actions.')
        self.assertContains(response, 'requester')


class ReportAccessTests(TestCase):
    def test_anonymous_user_is_redirected_to_reports_login(self):
        response = self.client.get('/reports/')

        self.assertRedirects(response, '/accounts/login/?next=/reports/')

    def test_authenticated_user_can_open_reports(self):
        user = get_user_model().objects.create_user(
            username='report-viewer',
            password='test-password-123',
        )
        self.client.force_login(user)

        response = self.client.get('/reports/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Procurement Reports')
