from django.contrib.auth.models import Group
from django.test import TestCase

from .roles import ROLE_NAMES


class RoleGroupTests(TestCase):
    def test_all_project_roles_are_seeded(self):
        self.assertEqual(
            set(Group.objects.values_list('name', flat=True)),
            set(ROLE_NAMES),
        )
