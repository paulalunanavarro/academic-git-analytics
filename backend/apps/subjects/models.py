from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.db.models.signals import m2m_changed
from django.dispatch import receiver


class Subject(models.Model):
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    academic_year = models.CharField(max_length=9)
    is_active = models.BooleanField(default=True)
    professors = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="teaching_subjects",
        blank=True,
        limit_choices_to={"role": "professor"},
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("code"),
                "academic_year",
                name="unique_subject_code_academic_year",
            ),
        ]
        ordering = ["-academic_year", "code"]

    def __str__(self):
        return f"{self.code} - {self.name} ({self.academic_year})"


@receiver(m2m_changed, sender=Subject.professors.through)
def validate_subject_professors(
    sender,
    instance,
    action,
    reverse,
    model,
    pk_set,
    **kwargs,
):
    if action != "pre_add" or not pk_set:
        return
    if reverse:
        has_invalid_professor = not instance.is_professor
    else:
        has_invalid_professor = model.objects.filter(pk__in=pk_set).exclude(
            role="professor"
        ).exists()
    if has_invalid_professor:
        raise ValidationError(
            "Only users with the professor role can teach subjects."
        )
