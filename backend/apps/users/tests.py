from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from .models import User


class UserRoleTests(TestCase):
    def test_professor_user_is_valid(self):
        professor = User(
            username="professor",
            role=User.Role.PROFESSOR,
            is_staff=True,
        )
        professor.set_unusable_password()

        professor.full_clean()
        professor.save()

        self.assertTrue(professor.is_professor)
        self.assertFalse(professor.is_student)
        self.assertTrue(professor.is_staff)

    def test_student_user_is_valid_and_is_the_safe_default(self):
        student = User(username="student")
        student.set_unusable_password()

        student.full_clean()
        student.save()

        self.assertEqual(student.role, User.Role.STUDENT)
        self.assertTrue(student.is_student)
        self.assertFalse(student.is_professor)
        self.assertFalse(student.is_staff)

    def test_create_superuser_always_results_in_professor_role(self):
        superuser = User.objects.create_superuser(
            username="administrator",
            email="administrator@example.test",
            password="test-password",
            role=User.Role.STUDENT,
        )

        self.assertEqual(superuser.role, User.Role.PROFESSOR)
        self.assertTrue(superuser.is_staff)
        self.assertTrue(superuser.is_superuser)

    def test_student_staff_state_is_rejected_by_validation(self):
        student = User(
            username="invalid-student",
            role=User.Role.STUDENT,
            is_staff=True,
        )

        with self.assertRaises(ValidationError) as raised:
            student.full_clean()

        self.assertIn("is_staff", raised.exception.message_dict)

    def test_direct_save_defensively_removes_student_staff_access(self):
        student = User.objects.create_user(
            username="saved-student",
            role=User.Role.STUDENT,
            is_staff=True,
        )

        self.assertFalse(student.is_staff)


class UserRoleMigrationTests(TransactionTestCase):
    migrate_from = [("users", "0001_initial")]
    migrate_to = [("users", "0002_user_role")]

    def test_existing_managers_become_professors_and_other_users_students(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps
        OldUser = old_apps.get_model("users", "User")
        regular = OldUser.objects.create(username="existing-regular")
        staff = OldUser.objects.create(username="existing-staff", is_staff=True)
        superuser = OldUser.objects.create(
            username="existing-superuser",
            is_staff=False,
            is_superuser=True,
        )

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        migrated_apps = executor.loader.project_state(self.migrate_to).apps
        MigratedUser = migrated_apps.get_model("users", "User")

        self.assertEqual(
            MigratedUser.objects.get(pk=regular.pk).role,
            "student",
        )
        self.assertEqual(
            MigratedUser.objects.get(pk=staff.pk).role,
            "professor",
        )
        migrated_superuser = MigratedUser.objects.get(pk=superuser.pk)
        self.assertEqual(migrated_superuser.role, "professor")
        self.assertTrue(migrated_superuser.is_staff)

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()
