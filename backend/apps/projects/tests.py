from unittest.mock import Mock

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.test.client import RequestFactory

from apps.subjects.models import Subject

from .admin import ProjectAdmin
from .models import Project


class ProjectAcademicContextTests(TestCase):
    def setUp(self):
        self.subject = Subject.objects.create(
            name="Artificial Intelligence II",
            code="AII",
            academic_year="2026-2027",
        )

    def test_valid_academic_contexts_are_persisted(self):
        cases = (
            (Project.WorkType.ASSIGNMENT, Project.CollaborationMode.GROUP, 4),
            (Project.WorkType.PROJECT, Project.CollaborationMode.GROUP, 4),
            (Project.WorkType.EXAM, Project.CollaborationMode.INDIVIDUAL, 1),
        )

        for index, (work_type, collaboration_mode, expected) in enumerate(cases):
            with self.subTest(
                work_type=work_type,
                collaboration_mode=collaboration_mode,
            ):
                project = self._project(
                    title=f"Academic work {index}",
                    work_type=work_type,
                    collaboration_mode=collaboration_mode,
                    expected_contributors=expected,
                )
                project.full_clean()
                project.save()
                stored = Project.objects.get(pk=project.pk)
                self.assertEqual(stored.work_type, work_type)
                self.assertEqual(stored.collaboration_mode, collaboration_mode)
                self.assertEqual(stored.expected_contributors, expected)

    def test_individual_work_rejects_more_than_one_expected_contributor(self):
        for expected in (2, 4):
            with self.subTest(expected=expected):
                project = self._project(
                    collaboration_mode=Project.CollaborationMode.INDIVIDUAL,
                    expected_contributors=expected,
                )

                with self.assertRaises(ValidationError) as raised:
                    project.full_clean()

                self.assertIn("expected_contributors", raised.exception.message_dict)

    def test_group_work_rejects_one_expected_contributor(self):
        project = self._project(
            collaboration_mode=Project.CollaborationMode.GROUP,
            expected_contributors=1,
        )

        with self.assertRaises(ValidationError) as raised:
            project.full_clean()

        self.assertIn("expected_contributors", raised.exception.message_dict)

    def test_database_constraint_rejects_invalid_context(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Project.objects.create(
                subject=self.subject,
                title="Invalid individual work",
                academic_year="2026-2027",
                collaboration_mode=Project.CollaborationMode.INDIVIDUAL,
                expected_contributors=2,
            )

    def test_defaults_keep_existing_creation_code_compatible(self):
        project = Project.objects.create(
            subject=self.subject,
            title="Existing group assignment",
            academic_year="2026-2027",
        )

        self.assertEqual(project.work_type, Project.WorkType.ASSIGNMENT)
        self.assertEqual(
            project.collaboration_mode,
            Project.CollaborationMode.GROUP,
        )
        self.assertEqual(project.expected_contributors, 4)

    def test_admin_form_accepts_valid_academic_context(self):
        model_admin = ProjectAdmin(Project, admin.site)
        request = RequestFactory().get("/admin/projects/project/add/")
        request.user = Mock()
        request.user.has_perm.return_value = True
        form_class = model_admin.get_form(request=request)
        form = form_class(
            data={
                "subject": self.subject.pk,
                "title": "Individual exam",
                "description": "",
                "academic_year": "2026-2027",
                "work_type": Project.WorkType.EXAM,
                "collaboration_mode": Project.CollaborationMode.INDIVIDUAL,
                "expected_contributors": 1,
                "status": Project.Status.DRAFT,
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        project = form.save()
        self.assertEqual(project.expected_contributors, 1)

    def _project(self, **overrides):
        values = {
            "subject": self.subject,
            "title": "Academic work",
            "academic_year": "2026-2027",
            "work_type": Project.WorkType.ASSIGNMENT,
            "collaboration_mode": Project.CollaborationMode.GROUP,
            "expected_contributors": 4,
        }
        values.update(overrides)
        return Project(**values)


class ProjectAcademicContextMigrationTests(TransactionTestCase):
    migrate_from = [("projects", "0001_initial")]
    migrate_to = [("projects", "0002_project_collaboration_mode_and_more")]

    def test_existing_project_receives_compatible_academic_context(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps
        Subject = old_apps.get_model("subjects", "Subject")
        OldProject = old_apps.get_model("projects", "Project")
        subject = Subject.objects.create(
            name="Existing subject",
            code="EXISTING",
            academic_year="2026-2027",
        )
        old_project = OldProject.objects.create(
            subject=subject,
            title="Existing project",
            academic_year="2026-2027",
        )

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        migrated_apps = executor.loader.project_state(self.migrate_to).apps
        MigratedProject = migrated_apps.get_model("projects", "Project")
        migrated_project = MigratedProject.objects.get(pk=old_project.pk)

        self.assertEqual(migrated_project.work_type, "assignment")
        self.assertEqual(migrated_project.collaboration_mode, "group")
        self.assertEqual(migrated_project.expected_contributors, 4)

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()
