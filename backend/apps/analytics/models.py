from django.db import models
from django.db.models import F, Q


class RepositoryMetrics(models.Model):
    repository = models.OneToOneField(
        "repositories.Repository",
        on_delete=models.CASCADE,
        related_name="metrics",
    )
    total_commits = models.PositiveBigIntegerField(default=0)
    total_contributors = models.PositiveIntegerField(default=0)
    total_additions = models.PositiveBigIntegerField(default=0)
    total_deletions = models.PositiveBigIntegerField(default=0)
    first_commit_date = models.DateTimeField(null=True, blank=True)
    last_commit_date = models.DateTimeField(null=True, blank=True)
    activity_days = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(first_commit_date__isnull=True)
                    | Q(last_commit_date__isnull=True)
                    | Q(first_commit_date__lte=F("last_commit_date"))
                ),
                name="metrics_commit_dates_in_order",
            ),
        ]

    def __str__(self):
        return f"Metrics for {self.repository}"
