from django.core.exceptions import ValidationError
from django.db import models


class Project(models.Model):
    class WorkType(models.TextChoices):
        ASSIGNMENT = "assignment", "Assignment"
        PROJECT = "project", "Project"
        EXAM = "exam", "Exam"

    class CollaborationMode(models.TextChoices):
        INDIVIDUAL = "individual", "Individual"
        GROUP = "group", "Group"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        ARCHIVED = "archived", "Archived"

    subject = models.ForeignKey(
        "subjects.Subject",
        on_delete=models.PROTECT,
        related_name="projects",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    academic_year = models.CharField(max_length=9)
    work_type = models.CharField(
        max_length=20,
        choices=WorkType.choices,
        default=WorkType.ASSIGNMENT,
    )
    collaboration_mode = models.CharField(
        max_length=20,
        choices=CollaborationMode.choices,
        default=CollaborationMode.GROUP,
    )
    expected_contributors = models.PositiveIntegerField(default=4)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        collaboration_mode="individual",
                        expected_contributors=1,
                    )
                    | models.Q(
                        collaboration_mode="group",
                        expected_contributors__gte=2,
                    )
                ),
                name="project_valid_collaboration_size",
            ),
        ]

    def clean(self):
        super().clean()
        if (
            self.collaboration_mode == self.CollaborationMode.INDIVIDUAL
            and self.expected_contributors != 1
        ):
            raise ValidationError(
                {
                    "expected_contributors": (
                        "Individual work must expect exactly one contributor."
                    )
                }
            )
        if (
            self.collaboration_mode == self.CollaborationMode.GROUP
            and (
                self.expected_contributors is None
                or self.expected_contributors < 2
            )
        ):
            raise ValidationError(
                {
                    "expected_contributors": (
                        "Group work must expect at least two contributors."
                    )
                }
            )

    def __str__(self):
        return self.title
