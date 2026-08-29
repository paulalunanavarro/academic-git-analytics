from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import TestCase
from django.test.client import RequestFactory

from apps.users.models import User

from .admin import SubjectAdmin
from .models import Subject


class SubjectProfessorTests(TestCase):
    def setUp(self):
        self.professor_a = User.objects.create_user(
            username="professor-a",
            role=User.Role.PROFESSOR,
            is_staff=True,
        )
        self.professor_b = User.objects.create_user(
            username="professor-b",
            role=User.Role.PROFESSOR,
            is_staff=True,
        )
        self.student = User.objects.create_user(username="student")

    def test_subject_can_have_one_or_multiple_professors(self):
        subject = self._subject("AII")

        subject.professors.add(self.professor_a, self.professor_b)

        self.assertCountEqual(
            subject.professors.all(),
            [self.professor_a, self.professor_b],
        )

    def test_professor_can_teach_multiple_subjects_through_reverse_relation(self):
        subject_a = self._subject("AII")
        subject_b = self._subject("PGPI")

        self.professor_a.teaching_subjects.add(subject_a, subject_b)

        self.assertCountEqual(
            self.professor_a.teaching_subjects.all(),
            [subject_a, subject_b],
        )

    def test_student_cannot_be_added_as_professor(self):
        subject = self._subject("AII")

        with self.assertRaises(ValidationError), transaction.atomic():
            subject.professors.add(self.student)
        with self.assertRaises(ValidationError), transaction.atomic():
            self.student.teaching_subjects.add(subject)

        self.assertFalse(subject.professors.exists())

    def test_admin_professor_field_excludes_students(self):
        model_admin = SubjectAdmin(Subject, admin.site)
        request = RequestFactory().get("/admin/subjects/subject/add/")
        request.user = User.objects.create_superuser(
            username="admin",
            password="test-password",
        )

        form = model_admin.get_form(request)()

        self.assertCountEqual(
            form.fields["professors"].queryset,
            [self.professor_a, self.professor_b, request.user],
        )
        self.assertNotIn(self.student, form.fields["professors"].queryset)

    def _subject(self, code):
        return Subject.objects.create(
            name=f"Subject {code}",
            code=code,
            academic_year="2026-2027",
        )
