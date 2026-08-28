from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower


class Repository(models.Model):
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        related_name="repositories",
    )
    name = models.CharField(max_length=255)
    github_url = models.URLField(max_length=500, unique=True)
    github_id = models.PositiveBigIntegerField(null=True, blank=True, unique=True)
    owner = models.CharField(max_length=255)
    default_branch = models.CharField(max_length=255, default="main")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_sync = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("owner"),
                Lower("name"),
                name="unique_repository_owner_name",
            ),
        ]
        ordering = ["owner", "name"]

    def __str__(self):
        return f"{self.owner}/{self.name}"


class Contributor(models.Model):
    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="contributors",
    )
    github_username = models.CharField(max_length=255, null=True, blank=True)
    display_name = models.CharField(max_length=255, blank=True)
    email = models.EmailField(blank=True)
    avatar_url = models.URLField(max_length=500, blank=True)
    synthetic_student_id = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("github_username"),
                "repository",
                condition=models.Q(github_username__isnull=False),
                name="unique_contributor_username_repository",
            ),
            models.UniqueConstraint(
                Lower("email"),
                "repository",
                condition=(
                    models.Q(github_username__isnull=True)
                    & ~models.Q(email="")
                ),
                name="unique_anonymous_email_repository",
            ),
            models.UniqueConstraint(
                Lower("display_name"),
                "repository",
                condition=(
                    models.Q(github_username__isnull=True, email="")
                    & ~models.Q(display_name="")
                ),
                name="unique_anonymous_name_repository",
            ),
            models.UniqueConstraint(
                Lower("synthetic_student_id"),
                "repository",
                condition=models.Q(synthetic_student_id__isnull=False),
                name="unique_synthetic_student_id_repository",
            ),
        ]
        ordering = ["github_username"]

    def __str__(self):
        return (
            self.github_username
            or self.display_name
            or self.email
            or f"Contributor {self.pk}"
        )


class Commit(models.Model):
    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="commits",
    )
    contributor = models.ForeignKey(
        Contributor,
        on_delete=models.SET_NULL,
        related_name="commits",
        null=True,
        blank=True,
    )
    sha = models.CharField(max_length=64)
    message = models.TextField(blank=True)
    author_name = models.CharField(max_length=255)
    author_email = models.EmailField(blank=True)
    committed_at = models.DateTimeField()
    additions = models.PositiveIntegerField(default=0)
    deletions = models.PositiveIntegerField(default=0)
    files_changed = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["repository", "sha"],
                name="unique_commit_sha_repository",
            ),
        ]
        ordering = ["-committed_at"]

    def clean(self):
        super().clean()
        if (
            self.contributor_id
            and self.repository_id
            and self.contributor.repository_id != self.repository_id
        ):
            raise ValidationError(
                {"contributor": "The contributor must belong to the commit repository."}
            )

    def __str__(self):
        return f"{self.sha[:7]} - {self.author_name}"
