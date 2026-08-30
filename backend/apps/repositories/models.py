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


class Issue(models.Model):
    class State(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="issues",
    )
    github_id = models.PositiveBigIntegerField()
    node_id = models.CharField(max_length=255, null=True, blank=True)
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=500)
    body = models.TextField(null=True, blank=True)
    state = models.CharField(max_length=20, choices=State.choices)
    state_reason = models.CharField(max_length=50, null=True, blank=True)
    locked = models.BooleanField(default=False)
    author_login = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_index=True,
    )
    author_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    author_type = models.CharField(max_length=50, null=True, blank=True)
    author_association = models.CharField(max_length=50, null=True, blank=True)
    comments_count = models.PositiveIntegerField(default=0)
    labels = models.JSONField(default=list)
    assignees = models.JSONField(default=list)
    milestone = models.JSONField(null=True, blank=True)
    reactions = models.JSONField(null=True, blank=True)
    github_url = models.URLField(max_length=500)
    github_created_at = models.DateTimeField()
    github_updated_at = models.DateTimeField()
    github_closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["repository", "github_id"],
                name="unique_issue_github_id_repository",
            ),
            models.UniqueConstraint(
                fields=["repository", "number"],
                name="unique_issue_number_repository",
            ),
        ]
        indexes = [
            models.Index(
                fields=["repository", "state", "github_created_at"],
                name="issue_repo_state_created_idx",
            ),
            models.Index(
                fields=["repository", "github_closed_at"],
                name="issue_repo_closed_idx",
            ),
        ]
        ordering = ["repository", "number"]

    def __str__(self):
        return f"{self.repository}#{self.number} - {self.title}"


class IssueComment(models.Model):
    issue = models.ForeignKey(
        Issue,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    github_id = models.PositiveBigIntegerField()
    node_id = models.CharField(max_length=255, null=True, blank=True)
    body = models.TextField(null=True, blank=True)
    author_login = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_index=True,
    )
    author_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    author_type = models.CharField(max_length=50, null=True, blank=True)
    author_association = models.CharField(max_length=50, null=True, blank=True)
    reactions = models.JSONField(null=True, blank=True)
    github_url = models.URLField(max_length=500)
    github_created_at = models.DateTimeField()
    github_updated_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["issue", "github_id"],
                name="unique_comment_github_id_issue",
            ),
        ]
        indexes = [
            models.Index(
                fields=["issue", "github_created_at"],
                name="comment_issue_created_idx",
            ),
        ]
        ordering = ["issue", "github_created_at", "github_id"]

    def __str__(self):
        author = self.author_login or "unknown author"
        return f"Comment {self.github_id} by {author} on {self.issue}"


class PullRequest(models.Model):
    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="pull_requests",
    )
    github_id = models.PositiveBigIntegerField()
    node_id = models.CharField(max_length=255, null=True, blank=True)
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=500)
    body = models.TextField(null=True, blank=True)
    state = models.CharField(max_length=50)
    locked = models.BooleanField(default=False)
    draft = models.BooleanField(default=False)
    merged = models.BooleanField(default=False)
    mergeable = models.BooleanField(null=True, blank=True)
    mergeable_state = models.CharField(max_length=50, null=True, blank=True)
    rebaseable = models.BooleanField(null=True, blank=True)
    author_login = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_index=True,
    )
    author_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    author_type = models.CharField(max_length=50, null=True, blank=True)
    author_association = models.CharField(max_length=50, null=True, blank=True)
    merged_by_login = models.CharField(max_length=255, null=True, blank=True)
    merged_by_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    merge_commit_sha = models.CharField(max_length=64, null=True, blank=True)
    head_ref = models.CharField(max_length=255)
    head_sha = models.CharField(max_length=64)
    head_repository_full_name = models.CharField(
        max_length=255,
        null=True,
        blank=True,
    )
    base_ref = models.CharField(max_length=255)
    base_sha = models.CharField(max_length=64)
    base_repository_full_name = models.CharField(
        max_length=255,
        null=True,
        blank=True,
    )
    commits_count = models.PositiveIntegerField(default=0)
    additions = models.PositiveIntegerField(default=0)
    deletions = models.PositiveIntegerField(default=0)
    changed_files = models.PositiveIntegerField(default=0)
    comments_count = models.PositiveIntegerField(default=0)
    review_comments_count = models.PositiveIntegerField(default=0)
    labels = models.JSONField(default=list)
    assignees = models.JSONField(default=list)
    requested_reviewers = models.JSONField(default=list)
    requested_teams = models.JSONField(default=list)
    milestone = models.JSONField(null=True, blank=True)
    github_url = models.URLField(max_length=500)
    diff_url = models.URLField(max_length=500, null=True, blank=True)
    patch_url = models.URLField(max_length=500, null=True, blank=True)
    github_created_at = models.DateTimeField()
    github_updated_at = models.DateTimeField()
    github_closed_at = models.DateTimeField(null=True, blank=True)
    github_merged_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["repository", "github_id"],
                name="unique_pr_github_id_repository",
            ),
            models.UniqueConstraint(
                fields=["repository", "number"],
                name="unique_pr_number_repository",
            ),
        ]
        indexes = [
            models.Index(
                fields=["repository", "state", "github_created_at"],
                name="pr_repo_state_created_idx",
            ),
            models.Index(
                fields=["repository", "merged", "github_merged_at"],
                name="pr_repo_merged_at_idx",
            ),
            models.Index(
                fields=["repository", "github_closed_at"],
                name="pr_repo_closed_idx",
            ),
        ]
        ordering = ["repository", "number"]

    def __str__(self):
        return f"{self.repository}#{self.number} - {self.title}"


class PullRequestComment(models.Model):
    pull_request = models.ForeignKey(
        PullRequest,
        on_delete=models.CASCADE,
        related_name="conversation_comments",
    )
    github_id = models.PositiveBigIntegerField()
    node_id = models.CharField(max_length=255, null=True, blank=True)
    body = models.TextField(null=True, blank=True)
    author_login = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_index=True,
    )
    author_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    author_type = models.CharField(max_length=50, null=True, blank=True)
    author_association = models.CharField(max_length=50, null=True, blank=True)
    reactions = models.JSONField(null=True, blank=True)
    github_url = models.URLField(max_length=500)
    github_created_at = models.DateTimeField()
    github_updated_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["pull_request", "github_id"],
                name="unique_pr_comment_github_id",
            ),
        ]
        indexes = [
            models.Index(
                fields=["pull_request", "github_created_at"],
                name="pr_comment_created_idx",
            ),
        ]
        ordering = ["pull_request", "github_created_at", "github_id"]

    def __str__(self):
        return f"Conversation comment {self.github_id} on {self.pull_request}"


class PullRequestReview(models.Model):
    pull_request = models.ForeignKey(
        PullRequest,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    github_id = models.PositiveBigIntegerField()
    node_id = models.CharField(max_length=255, null=True, blank=True)
    author_login = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_index=True,
    )
    author_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    author_type = models.CharField(max_length=50, null=True, blank=True)
    author_association = models.CharField(max_length=50, null=True, blank=True)
    body = models.TextField(null=True, blank=True)
    state = models.CharField(max_length=50)
    commit_id = models.CharField(max_length=64, null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    github_url = models.URLField(max_length=500, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["pull_request", "github_id"],
                name="unique_pr_review_github_id",
            ),
        ]
        indexes = [
            models.Index(
                fields=["pull_request", "state", "submitted_at"],
                name="pr_review_state_submitted_idx",
            ),
        ]
        ordering = ["pull_request", "submitted_at", "github_id"]

    def __str__(self):
        author = self.author_login or "unknown author"
        return f"{self.state} review by {author} on {self.pull_request}"


class PullRequestReviewComment(models.Model):
    pull_request = models.ForeignKey(
        PullRequest,
        on_delete=models.CASCADE,
        related_name="review_comments",
    )
    review = models.ForeignKey(
        PullRequestReview,
        on_delete=models.SET_NULL,
        related_name="comments",
        null=True,
        blank=True,
    )
    review_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    github_id = models.PositiveBigIntegerField()
    node_id = models.CharField(max_length=255, null=True, blank=True)
    body = models.TextField(null=True, blank=True)
    author_login = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_index=True,
    )
    author_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    author_type = models.CharField(max_length=50, null=True, blank=True)
    author_association = models.CharField(max_length=50, null=True, blank=True)
    commit_id = models.CharField(max_length=64, null=True, blank=True)
    original_commit_id = models.CharField(max_length=64, null=True, blank=True)
    path = models.CharField(max_length=500, null=True, blank=True)
    diff_hunk = models.TextField(null=True, blank=True)
    position = models.PositiveIntegerField(null=True, blank=True)
    original_position = models.PositiveIntegerField(null=True, blank=True)
    line = models.PositiveIntegerField(null=True, blank=True)
    original_line = models.PositiveIntegerField(null=True, blank=True)
    side = models.CharField(max_length=20, null=True, blank=True)
    start_line = models.PositiveIntegerField(null=True, blank=True)
    original_start_line = models.PositiveIntegerField(null=True, blank=True)
    start_side = models.CharField(max_length=20, null=True, blank=True)
    in_reply_to_github_id = models.PositiveBigIntegerField(null=True, blank=True)
    subject_type = models.CharField(max_length=50, null=True, blank=True)
    reactions = models.JSONField(null=True, blank=True)
    github_url = models.URLField(max_length=500)
    github_created_at = models.DateTimeField()
    github_updated_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["pull_request", "github_id"],
                name="unique_pr_review_comment_id",
            ),
        ]
        indexes = [
            models.Index(
                fields=["pull_request", "github_created_at"],
                name="pr_review_comment_created_idx",
            ),
        ]
        ordering = ["pull_request", "github_created_at", "github_id"]

    def clean(self):
        super().clean()
        if (
            self.review_id
            and self.pull_request_id
            and self.review.pull_request_id != self.pull_request_id
        ):
            raise ValidationError(
                {"review": "The review must belong to the comment pull request."}
            )

    def __str__(self):
        return f"Review comment {self.github_id} on {self.pull_request}"


class Branch(models.Model):
    repository = models.ForeignKey(
        Repository,
        on_delete=models.CASCADE,
        related_name="branches",
    )
    name = models.CharField(max_length=255)
    head_sha = models.CharField(max_length=64)
    head_commit_url = models.URLField(max_length=500, null=True, blank=True)
    protected = models.BooleanField(default=False)
    is_default = models.BooleanField(default=False)
    protection = models.JSONField(null=True, blank=True)
    protection_url = models.URLField(max_length=500, null=True, blank=True)
    last_synced_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["repository", "name"],
                name="unique_branch_name_repository",
            ),
            models.UniqueConstraint(
                fields=["repository"],
                condition=models.Q(is_default=True),
                name="unique_default_branch_repository",
            ),
        ]
        ordering = ["repository", "name"]

    def __str__(self):
        return f"{self.repository}:{self.name}"
