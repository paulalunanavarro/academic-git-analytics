from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        PROFESSOR = "professor", "Professor"
        STUDENT = "student", "Student"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
    )

    @property
    def is_professor(self):
        return self.role == self.Role.PROFESSOR

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    def clean(self):
        super().clean()
        if self.is_superuser and not self.is_professor:
            raise ValidationError(
                {"role": "A superuser must have the professor role."}
            )
        if self.is_student and self.is_staff:
            raise ValidationError(
                {"is_staff": "A student cannot have staff access."}
            )

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.PROFESSOR
            self.is_staff = True
        elif self.is_student:
            self.is_staff = False

        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {
                "role",
                "is_staff",
            }
        super().save(*args, **kwargs)
