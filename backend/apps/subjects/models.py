from django.db import models
from django.db.models.functions import Lower


class Subject(models.Model):
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    academic_year = models.CharField(max_length=9)
    is_active = models.BooleanField(default=True)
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
