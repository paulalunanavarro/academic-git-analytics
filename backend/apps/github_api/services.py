from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
from urllib.parse import urlparse

from .client import (
    STATISTIC_AVAILABLE,
    STATISTIC_EMPTY,
    STATISTIC_PENDING,
    STATISTIC_UNAVAILABLE,
    GitHubInvalidResponseError,
    GitHubNotFoundError,
)


class SyntheticManifestError(GitHubInvalidResponseError):
    pass


class AcademicContextMismatchError(Exception):
    pass


@dataclass(frozen=True)
class GitHubRepositoryData:
    github_id: int
    name: str
    owner: str
    github_url: str
    default_branch: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class GitHubContributorData:
    github_username: str | None
    display_name: str
    email: str
    avatar_url: str
    synthetic_student_id: str | None = None


@dataclass(frozen=True)
class GitHubCommitData:
    sha: str
    message: str
    author_name: str
    author_email: str
    committed_at: datetime
    additions: int
    deletions: int
    files_changed: int
    contributor_username: str | None


@dataclass(frozen=True)
class GitHubIssueData:
    github_id: int
    node_id: str | None
    number: int
    title: str
    body: str | None
    state: str
    state_reason: str | None
    locked: bool
    author_login: str | None
    author_github_id: int | None
    author_type: str | None
    author_association: str | None
    comments_count: int
    labels: list
    assignees: list
    milestone: dict | None
    reactions: dict | None
    github_url: str
    github_created_at: datetime
    github_updated_at: datetime
    github_closed_at: datetime | None


@dataclass(frozen=True)
class GitHubIssueCommentData:
    issue_number: int
    github_id: int
    node_id: str | None
    body: str | None
    author_login: str | None
    author_github_id: int | None
    author_type: str | None
    author_association: str | None
    reactions: dict | None
    github_url: str
    github_created_at: datetime
    github_updated_at: datetime


@dataclass(frozen=True)
class GitHubPullRequestData:
    github_id: int
    node_id: str | None
    number: int
    title: str
    body: str | None
    state: str
    locked: bool
    draft: bool
    merged: bool
    mergeable: bool | None
    mergeable_state: str | None
    rebaseable: bool | None
    author_login: str | None
    author_github_id: int | None
    author_type: str | None
    author_association: str | None
    merged_by_login: str | None
    merged_by_github_id: int | None
    merge_commit_sha: str | None
    head_ref: str
    head_sha: str
    head_repository_full_name: str | None
    base_ref: str
    base_sha: str
    base_repository_full_name: str | None
    commits_count: int
    additions: int
    deletions: int
    changed_files: int
    comments_count: int
    review_comments_count: int
    labels: list
    assignees: list
    requested_reviewers: list
    requested_teams: list
    milestone: dict | None
    github_url: str
    diff_url: str | None
    patch_url: str | None
    github_created_at: datetime
    github_updated_at: datetime
    github_closed_at: datetime | None
    github_merged_at: datetime | None


@dataclass(frozen=True)
class GitHubPullRequestCommentData:
    pull_request_number: int
    github_id: int
    node_id: str | None
    body: str | None
    author_login: str | None
    author_github_id: int | None
    author_type: str | None
    author_association: str | None
    reactions: dict | None
    github_url: str
    github_created_at: datetime
    github_updated_at: datetime


@dataclass(frozen=True)
class GitHubPullRequestReviewData:
    pull_request_number: int
    github_id: int
    node_id: str | None
    author_login: str | None
    author_github_id: int | None
    author_type: str | None
    author_association: str | None
    body: str | None
    state: str
    commit_id: str | None
    submitted_at: datetime | None
    github_url: str | None


@dataclass(frozen=True)
class GitHubPullRequestReviewCommentData:
    pull_request_number: int
    review_github_id: int | None
    github_id: int
    node_id: str | None
    body: str | None
    author_login: str | None
    author_github_id: int | None
    author_type: str | None
    author_association: str | None
    commit_id: str | None
    original_commit_id: str | None
    path: str | None
    diff_hunk: str | None
    position: int | None
    original_position: int | None
    line: int | None
    original_line: int | None
    side: str | None
    start_line: int | None
    original_start_line: int | None
    start_side: str | None
    in_reply_to_github_id: int | None
    subject_type: str | None
    reactions: dict | None
    github_url: str
    github_created_at: datetime
    github_updated_at: datetime


@dataclass(frozen=True)
class GitHubBranchData:
    name: str
    head_sha: str
    head_commit_url: str | None
    protected: bool
    protection: dict | None
    protection_url: str | None


@dataclass(frozen=True)
class GitHubWorkflowData:
    github_id: int
    node_id: str | None
    name: str
    path: str
    state: str
    github_url: str
    html_url: str | None
    badge_url: str | None
    github_created_at: datetime
    github_updated_at: datetime


@dataclass(frozen=True)
class GitHubWorkflowRunData:
    github_id: int
    node_id: str | None
    name: str | None
    display_title: str
    run_number: int
    run_attempt: int
    event: str
    status: str
    conclusion: str | None
    workflow_github_id: int
    check_suite_id: int | None
    check_suite_node_id: str | None
    head_branch: str | None
    head_sha: str
    actor_login: str | None
    actor_github_id: int | None
    triggering_actor_login: str | None
    triggering_actor_github_id: int | None
    github_created_at: datetime
    github_updated_at: datetime
    run_started_at: datetime | None
    github_url: str
    html_url: str
    jobs_url: str
    logs_url: str
    artifacts_url: str
    cancel_url: str
    rerun_url: str


@dataclass(frozen=True)
class GitHubWorkflowStepData:
    number: int
    name: str
    status: str
    conclusion: str | None
    started_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True)
class GitHubWorkflowJobData:
    workflow_run_github_id: int
    github_id: int
    node_id: str | None
    name: str
    status: str
    conclusion: str | None
    head_sha: str
    runner_id: int | None
    runner_name: str | None
    runner_group_id: int | None
    runner_group_name: str | None
    labels: list
    started_at: datetime | None
    completed_at: datetime | None
    github_url: str
    html_url: str
    steps: tuple[GitHubWorkflowStepData, ...]


@dataclass(frozen=True)
class GitHubWorkflowArtifactData:
    workflow_run_github_id: int
    github_id: int
    node_id: str | None
    name: str
    size_in_bytes: int
    expired: bool
    digest: str | None
    archive_download_url: str
    github_created_at: datetime
    github_updated_at: datetime
    expires_at: datetime | None


@dataclass(frozen=True)
class GitHubStatisticBlockData:
    state: str
    payload: list | dict | None
    http_status: int
    detail: str | None


@dataclass(frozen=True)
class GitHubRepositoryStatisticsData:
    commit_activity: GitHubStatisticBlockData
    code_frequency: GitHubStatisticBlockData
    contributor_activity: GitHubStatisticBlockData
    participation: GitHubStatisticBlockData
    punch_card: GitHubStatisticBlockData
    source_default_branch_sha: str | None


@dataclass(frozen=True)
class GitHubRepositorySnapshot:
    repository: GitHubRepositoryData
    contributors: tuple[GitHubContributorData, ...]
    commits: tuple[GitHubCommitData, ...]
    issues: tuple[GitHubIssueData, ...] = ()
    issue_comments: tuple[GitHubIssueCommentData, ...] = ()
    pull_requests: tuple[GitHubPullRequestData, ...] = ()
    pull_request_comments: tuple[GitHubPullRequestCommentData, ...] = ()
    pull_request_reviews: tuple[GitHubPullRequestReviewData, ...] = ()
    pull_request_review_comments: tuple[
        GitHubPullRequestReviewCommentData, ...
    ] = ()
    branches: tuple[GitHubBranchData, ...] = ()
    workflows: tuple[GitHubWorkflowData, ...] = ()
    workflow_runs: tuple[GitHubWorkflowRunData, ...] = ()
    workflow_jobs: tuple[GitHubWorkflowJobData, ...] = ()
    workflow_artifacts: tuple[GitHubWorkflowArtifactData, ...] = ()
    repository_statistics: GitHubRepositoryStatisticsData | None = None


@dataclass(frozen=True)
class RepositoryAcademicContext:
    work_type: str
    collaboration_mode: str
    expected_contributors: int


@dataclass(frozen=True)
class SyntheticContributorIdentity:
    synthetic_student_id: str | None
    name: str
    email: str


@dataclass(frozen=True)
class SyntheticRepositoryManifest:
    academic_context: RepositoryAcademicContext
    identities: tuple[SyntheticContributorIdentity, ...]


class GitHubRepositoryService:
    def __init__(self, client):
        self.client = client

    def fetch_repository(self, owner, repository):
        return self._transform_repository(
            self.client.get_repository(owner, repository)
        )

    def fetch_synthetic_manifest(
        self,
        owner,
        repository,
        ref=None,
    ):
        try:
            content = self.client.get_repository_file(
                owner,
                repository,
                "synthetic_manifest.json",
                ref=ref,
            )
        except GitHubNotFoundError:
            return None

        try:
            manifest = json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SyntheticManifestError(
                "synthetic_manifest.json is not valid UTF-8 JSON."
            ) from exc
        if not isinstance(manifest, dict):
            raise SyntheticManifestError(
                "synthetic_manifest.json must contain a JSON object."
            )
        if manifest.get("synthetic") is not True:
            return None

        context = manifest.get("academic_context")
        if not isinstance(context, dict):
            raise SyntheticManifestError(
                "Synthetic manifest is missing a valid academic_context object."
            )
        work_type = context.get("work_type")
        collaboration_mode = context.get("collaboration_mode")
        expected_contributors = context.get("expected_contributors")
        if not isinstance(work_type, str) or not work_type:
            raise SyntheticManifestError(
                "Synthetic manifest academic_context has an invalid work_type."
            )
        if not isinstance(collaboration_mode, str) or not collaboration_mode:
            raise SyntheticManifestError(
                "Synthetic manifest academic_context has an invalid "
                "collaboration_mode."
            )
        if (
            isinstance(expected_contributors, bool)
            or not isinstance(expected_contributors, int)
            or expected_contributors <= 0
        ):
            raise SyntheticManifestError(
                "Synthetic manifest academic_context has an invalid "
                "expected_contributors."
            )
        academic_context = RepositoryAcademicContext(
            work_type,
            collaboration_mode,
            expected_contributors,
        )
        return SyntheticRepositoryManifest(
            academic_context=academic_context,
            identities=self._load_synthetic_identities(manifest),
        )

    def fetch_synthetic_academic_context(
        self,
        owner,
        repository,
        ref=None,
    ):
        manifest = self.fetch_synthetic_manifest(
            owner,
            repository,
            ref=ref,
        )
        return manifest.academic_context if manifest else None

    def fetch(
        self,
        owner,
        repository,
        repository_data=None,
        synthetic_identities=(),
    ):
        repository_data = repository_data or self.fetch_repository(owner, repository)
        contributors = {}

        for payload in self.client.iter_contributors(owner, repository):
            contributor = self._load_contributor(payload)
            if contributor:
                contributors[self._contributor_key(contributor)] = contributor

        commits = []
        for summary in self.client.iter_commits(owner, repository):
            sha = self._required_string(summary, "sha", "commit summary")
            detail = self.client.get_commit(owner, repository, sha)
            commit = self._transform_commit(detail)
            commits.append(commit)

            identity = self._commit_contributor_key(commit)
            if identity and identity not in contributors:
                if commit.contributor_username:
                    contributor = self._load_contributor(
                        detail.get("author")
                        or {"login": commit.contributor_username}
                    )
                else:
                    contributor = GitHubContributorData(
                        github_username=None,
                        display_name=commit.author_name,
                        email=commit.author_email,
                        avatar_url="",
                    )
                if contributor:
                    contributors[identity] = contributor

        contributors = self._apply_synthetic_identities(
            tuple(contributors.values()),
            synthetic_identities,
        )
        issue_payloads = tuple(self.client.iter_issues(owner, repository))
        issues = tuple(
            self._transform_issue(payload)
            for payload in issue_payloads
            if self._is_real_issue(payload)
        )
        real_issue_numbers = {issue.number for issue in issues}

        pull_requests = []
        pull_request_reviews = []
        pull_request_review_comments = []
        for summary in self.client.iter_pull_requests(owner, repository):
            pull_number = self._positive_integer(
                summary.get("number") if isinstance(summary, dict) else None,
                "pull request number",
            )
            detail = self.client.get_pull_request(
                owner, repository, pull_number
            )
            pull_request = self._transform_pull_request(detail)
            if pull_request.number != pull_number:
                raise GitHubInvalidResponseError(
                    "GitHub pull request detail has an unexpected number."
                )
            pull_requests.append(pull_request)
            pull_request_reviews.extend(
                self._transform_pull_request_review(payload, pull_number)
                for payload in self.client.iter_pull_request_reviews(
                    owner, repository, pull_number
                )
            )
            pull_request_review_comments.extend(
                self._transform_pull_request_review_comment(
                    payload, pull_number
                )
                for payload in self.client.iter_pull_request_review_comments(
                    owner, repository, pull_number
                )
            )

        pull_requests = tuple(pull_requests)
        real_pull_request_numbers = {
            pull_request.number for pull_request in pull_requests
        }
        conversation_payloads = tuple(
            self.client.iter_issue_comments(owner, repository)
        )
        issue_comments = tuple(
            comment
            for payload in conversation_payloads
            for comment in (self._transform_issue_comment(payload),)
            if comment.issue_number in real_issue_numbers
        )
        pull_request_comments = tuple(
            comment
            for payload in conversation_payloads
            for comment in (self._transform_pull_request_comment(payload),)
            if comment.pull_request_number in real_pull_request_numbers
        )
        branches = tuple(
            self._transform_branch(payload)
            for payload in self.client.iter_branches(owner, repository)
        )
        workflows = tuple(
            self._transform_workflow(payload)
            for payload in self.client.iter_workflows(owner, repository)
        )
        workflow_runs = tuple(
            self._transform_workflow_run(payload)
            for payload in self.client.iter_workflow_runs(owner, repository)
        )
        workflow_jobs = tuple(
            self._transform_workflow_job(payload, run.github_id)
            for run in workflow_runs
            for payload in self.client.iter_workflow_jobs(
                owner,
                repository,
                run.github_id,
            )
        )
        workflow_artifacts = tuple(
            self._transform_workflow_artifact(payload)
            for payload in self.client.iter_workflow_artifacts(
                owner,
                repository,
            )
        )
        repository_statistics = GitHubRepositoryStatisticsData(
            commit_activity=self._transform_statistic_block(
                self.client.get_commit_activity(owner, repository),
                self._transform_commit_activity,
                "commit activity",
            ),
            code_frequency=self._transform_statistic_block(
                self.client.get_code_frequency(owner, repository),
                self._transform_code_frequency,
                "code frequency",
            ),
            contributor_activity=self._transform_statistic_block(
                self.client.get_contributor_activity(owner, repository),
                self._transform_contributor_activity,
                "contributor activity",
            ),
            participation=self._transform_statistic_block(
                self.client.get_participation(owner, repository),
                self._transform_participation,
                "participation",
            ),
            punch_card=self._transform_statistic_block(
                self.client.get_punch_card(owner, repository),
                self._transform_punch_card,
                "punch card",
            ),
            source_default_branch_sha=next(
                (
                    branch.head_sha
                    for branch in branches
                    if branch.name == repository_data.default_branch
                ),
                None,
            ),
        )
        return GitHubRepositorySnapshot(
            repository=repository_data,
            contributors=contributors,
            commits=tuple(commits),
            issues=issues,
            issue_comments=issue_comments,
            pull_requests=pull_requests,
            pull_request_comments=pull_request_comments,
            pull_request_reviews=tuple(pull_request_reviews),
            pull_request_review_comments=tuple(
                pull_request_review_comments
            ),
            branches=branches,
            workflows=workflows,
            workflow_runs=workflow_runs,
            workflow_jobs=workflow_jobs,
            workflow_artifacts=workflow_artifacts,
            repository_statistics=repository_statistics,
        )

    def _load_synthetic_identities(self, manifest):
        payload = manifest.get("identities", [])
        if not isinstance(payload, list):
            raise SyntheticManifestError(
                "Synthetic manifest identities must be a list."
            )

        identities = []
        seen_student_ids = set()
        for position, item in enumerate(payload):
            if not isinstance(item, dict):
                raise SyntheticManifestError(
                    f"Synthetic manifest identity {position} must be an object."
                )
            name = item.get("name", "")
            email = item.get("email", "")
            synthetic_student_id = item.get("synthetic_student_id")
            if not isinstance(name, str) or not isinstance(email, str):
                raise SyntheticManifestError(
                    f"Synthetic manifest identity {position} has an invalid "
                    "name or email."
                )
            if synthetic_student_id is not None and (
                not isinstance(synthetic_student_id, str)
                or not synthetic_student_id.strip()
            ):
                raise SyntheticManifestError(
                    f"Synthetic manifest identity {position} has an invalid "
                    "synthetic_student_id."
                )
            if synthetic_student_id is not None:
                normalized_id = synthetic_student_id.casefold()
                if normalized_id in seen_student_ids:
                    raise SyntheticManifestError(
                        "Synthetic manifest contains duplicate "
                        "synthetic_student_id values."
                    )
                seen_student_ids.add(normalized_id)
            identities.append(
                SyntheticContributorIdentity(
                    synthetic_student_id=synthetic_student_id,
                    name=name,
                    email=email,
                )
            )
        return tuple(identities)

    def _apply_synthetic_identities(self, contributors, identities):
        if not identities:
            return contributors

        contributor_name_counts = Counter(
            contributor.display_name.casefold()
            for contributor in contributors
            if contributor.display_name
        )
        resolved = []
        for contributor in contributors:
            identity = None
            email_matches = []
            if contributor.email:
                normalized_email = contributor.email.casefold()
                email_matches = [
                    candidate
                    for candidate in identities
                    if candidate.email
                    and candidate.email.casefold() == normalized_email
                ]
            if len(email_matches) == 1:
                identity = email_matches[0]
            elif not email_matches and contributor.display_name:
                normalized_name = contributor.display_name.casefold()
                name_matches = [
                    candidate
                    for candidate in identities
                    if candidate.name
                    and candidate.name.casefold() == normalized_name
                ]
                if (
                    len(name_matches) == 1
                    and contributor_name_counts[normalized_name] == 1
                ):
                    identity = name_matches[0]

            if identity and identity.synthetic_student_id is not None:
                contributor = replace(
                    contributor,
                    synthetic_student_id=identity.synthetic_student_id,
                )
            resolved.append(contributor)
        return tuple(resolved)

    def _load_contributor(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid contributor entry."
            )

        username = payload.get("login")
        if not isinstance(username, str) or not username:
            display_name = self._optional_string(payload.get("name"))
            email = self._optional_string(payload.get("email"))
            if not display_name and not email:
                return None
            return GitHubContributorData(
                github_username=None,
                display_name=display_name,
                email=email,
                avatar_url=self._optional_string(payload.get("avatar_url")),
            )

        try:
            user = self.client.get_user(username)
        except GitHubNotFoundError:
            user = payload

        return GitHubContributorData(
            github_username=username,
            display_name=self._optional_string(user.get("name")),
            email=self._optional_string(user.get("email")),
            avatar_url=self._optional_string(
                user.get("avatar_url") or payload.get("avatar_url")
            ),
        )

    def _contributor_key(self, contributor):
        if contributor.github_username:
            return ("username", contributor.github_username.casefold())
        if contributor.email:
            return ("email", contributor.email.casefold())
        return ("name", contributor.display_name.casefold())

    def _commit_contributor_key(self, commit):
        if commit.contributor_username:
            return ("username", commit.contributor_username.casefold())
        if commit.author_email:
            return ("email", commit.author_email.casefold())
        if commit.author_name:
            return ("name", commit.author_name.casefold())
        return None

    def _transform_repository(self, payload):
        owner = payload.get("owner")
        if not isinstance(owner, dict):
            raise GitHubInvalidResponseError(
                "GitHub repository data does not contain a valid owner."
            )

        github_id = payload.get("id")
        if not isinstance(github_id, int) or github_id < 0:
            raise GitHubInvalidResponseError(
                "GitHub repository data does not contain a valid id."
            )

        return GitHubRepositoryData(
            github_id=github_id,
            name=self._required_string(payload, "name", "repository"),
            owner=self._required_string(owner, "login", "repository owner"),
            github_url=self._required_string(payload, "html_url", "repository"),
            default_branch=self._required_string(
                payload, "default_branch", "repository"
            ),
            created_at=self._parse_datetime(payload.get("created_at"), "created_at"),
            updated_at=self._parse_datetime(payload.get("updated_at"), "updated_at"),
        )

    def _transform_commit(self, payload):
        commit_payload = payload.get("commit")
        if not isinstance(commit_payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub commit data does not contain commit metadata."
            )

        author = commit_payload.get("author") or commit_payload.get("committer")
        if not isinstance(author, dict):
            raise GitHubInvalidResponseError(
                "GitHub commit data does not contain author metadata."
            )

        github_author = payload.get("author")
        contributor_username = None
        if isinstance(github_author, dict):
            login = github_author.get("login")
            if isinstance(login, str) and login:
                contributor_username = login

        stats = payload.get("stats") or {}
        if not isinstance(stats, dict):
            raise GitHubInvalidResponseError(
                "GitHub commit data contains invalid statistics."
            )

        files = payload.get("files") or []
        if not isinstance(files, list):
            raise GitHubInvalidResponseError(
                "GitHub commit data contains an invalid files list."
            )

        return GitHubCommitData(
            sha=self._required_string(payload, "sha", "commit"),
            message=self._optional_string(commit_payload.get("message")),
            author_name=self._optional_string(author.get("name")),
            author_email=self._optional_string(author.get("email")),
            committed_at=self._parse_datetime(author.get("date"), "commit date"),
            additions=self._nonnegative_integer(stats.get("additions", 0), "additions"),
            deletions=self._nonnegative_integer(stats.get("deletions", 0), "deletions"),
            files_changed=len(files),
            contributor_username=contributor_username,
        )

    def _is_real_issue(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid issue entry."
            )
        return "pull_request" not in payload

    def _transform_issue(self, payload):
        author = self._transform_actor(payload.get("user"), "issue")
        state = self._required_string(payload, "state", "issue")
        if state not in {"open", "closed"}:
            raise GitHubInvalidResponseError(
                "GitHub issue data contains an invalid state."
            )

        locked = payload.get("locked")
        if not isinstance(locked, bool):
            raise GitHubInvalidResponseError(
                "GitHub issue data contains an invalid locked value."
            )

        return GitHubIssueData(
            github_id=self._nonnegative_integer(payload.get("id"), "issue id"),
            node_id=self._nullable_string(payload.get("node_id"), "node_id"),
            number=self._positive_integer(payload.get("number"), "issue number"),
            title=self._required_string(payload, "title", "issue"),
            body=self._nullable_string(payload.get("body"), "body"),
            state=state,
            state_reason=self._nullable_string(
                payload.get("state_reason"), "state_reason"
            ),
            locked=locked,
            author_login=author[0],
            author_github_id=author[1],
            author_type=author[2],
            author_association=self._nullable_string(
                payload.get("author_association"), "author_association"
            ),
            comments_count=self._nonnegative_integer(
                payload.get("comments", 0), "comments"
            ),
            labels=self._json_list(payload.get("labels", []), "labels"),
            assignees=self._json_list(payload.get("assignees", []), "assignees"),
            milestone=self._nullable_json_object(
                payload.get("milestone"), "milestone"
            ),
            reactions=self._nullable_json_object(
                payload.get("reactions"), "reactions"
            ),
            github_url=self._required_string(payload, "html_url", "issue"),
            github_created_at=self._parse_datetime(
                payload.get("created_at"), "issue created_at"
            ),
            github_updated_at=self._parse_datetime(
                payload.get("updated_at"), "issue updated_at"
            ),
            github_closed_at=self._parse_nullable_datetime(
                payload.get("closed_at"), "issue closed_at"
            ),
        )

    def _transform_issue_comment(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid issue comment entry."
            )
        author = self._transform_actor(payload.get("user"), "issue comment")
        issue_number = self._issue_number_from_url(payload.get("issue_url"))
        return GitHubIssueCommentData(
            issue_number=issue_number,
            github_id=self._nonnegative_integer(
                payload.get("id"), "issue comment id"
            ),
            node_id=self._nullable_string(payload.get("node_id"), "node_id"),
            body=self._nullable_string(payload.get("body"), "body"),
            author_login=author[0],
            author_github_id=author[1],
            author_type=author[2],
            author_association=self._nullable_string(
                payload.get("author_association"), "author_association"
            ),
            reactions=self._nullable_json_object(
                payload.get("reactions"), "reactions"
            ),
            github_url=self._required_string(
                payload, "html_url", "issue comment"
            ),
            github_created_at=self._parse_datetime(
                payload.get("created_at"), "issue comment created_at"
            ),
            github_updated_at=self._parse_datetime(
                payload.get("updated_at"), "issue comment updated_at"
            ),
        )

    def _transform_pull_request(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned invalid pull request data."
            )
        author = self._transform_actor(payload.get("user"), "pull request")
        merged_by = self._transform_actor(
            payload.get("merged_by"), "pull request merger"
        )
        head = self._transform_pull_request_branch(payload.get("head"), "head")
        base = self._transform_pull_request_branch(payload.get("base"), "base")

        return GitHubPullRequestData(
            github_id=self._nonnegative_integer(
                payload.get("id"), "pull request id"
            ),
            node_id=self._nullable_string(payload.get("node_id"), "node_id"),
            number=self._positive_integer(
                payload.get("number"), "pull request number"
            ),
            title=self._required_string(payload, "title", "pull request"),
            body=self._nullable_string(payload.get("body"), "body"),
            state=self._required_string(payload, "state", "pull request"),
            locked=self._required_bool(payload.get("locked"), "locked"),
            draft=self._required_bool(payload.get("draft"), "draft"),
            merged=self._required_bool(payload.get("merged"), "merged"),
            mergeable=self._nullable_bool(
                payload.get("mergeable"), "mergeable"
            ),
            mergeable_state=self._nullable_string(
                payload.get("mergeable_state"), "mergeable_state"
            ),
            rebaseable=self._nullable_bool(
                payload.get("rebaseable"), "rebaseable"
            ),
            author_login=author[0],
            author_github_id=author[1],
            author_type=author[2],
            author_association=self._nullable_string(
                payload.get("author_association"), "author_association"
            ),
            merged_by_login=merged_by[0],
            merged_by_github_id=merged_by[1],
            merge_commit_sha=self._nullable_string(
                payload.get("merge_commit_sha"), "merge_commit_sha"
            ),
            head_ref=head[0],
            head_sha=head[1],
            head_repository_full_name=head[2],
            base_ref=base[0],
            base_sha=base[1],
            base_repository_full_name=base[2],
            commits_count=self._nonnegative_integer(
                payload.get("commits"), "pull request commits"
            ),
            additions=self._nonnegative_integer(
                payload.get("additions"), "pull request additions"
            ),
            deletions=self._nonnegative_integer(
                payload.get("deletions"), "pull request deletions"
            ),
            changed_files=self._nonnegative_integer(
                payload.get("changed_files"), "pull request changed_files"
            ),
            comments_count=self._nonnegative_integer(
                payload.get("comments"), "pull request comments"
            ),
            review_comments_count=self._nonnegative_integer(
                payload.get("review_comments"),
                "pull request review_comments",
            ),
            labels=self._json_list(payload.get("labels", []), "labels"),
            assignees=self._json_list(
                payload.get("assignees", []), "assignees"
            ),
            requested_reviewers=self._json_list(
                payload.get("requested_reviewers", []),
                "requested_reviewers",
            ),
            requested_teams=self._json_list(
                payload.get("requested_teams", []), "requested_teams"
            ),
            milestone=self._nullable_json_object(
                payload.get("milestone"), "milestone"
            ),
            github_url=self._required_string(
                payload, "html_url", "pull request"
            ),
            diff_url=self._nullable_string(payload.get("diff_url"), "diff_url"),
            patch_url=self._nullable_string(
                payload.get("patch_url"), "patch_url"
            ),
            github_created_at=self._parse_datetime(
                payload.get("created_at"), "pull request created_at"
            ),
            github_updated_at=self._parse_datetime(
                payload.get("updated_at"), "pull request updated_at"
            ),
            github_closed_at=self._parse_nullable_datetime(
                payload.get("closed_at"), "pull request closed_at"
            ),
            github_merged_at=self._parse_nullable_datetime(
                payload.get("merged_at"), "pull request merged_at"
            ),
        )

    def _transform_pull_request_comment(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid pull request comment entry."
            )
        author = self._transform_actor(
            payload.get("user"), "pull request comment"
        )
        return GitHubPullRequestCommentData(
            pull_request_number=self._issue_number_from_url(
                payload.get("issue_url")
            ),
            github_id=self._nonnegative_integer(
                payload.get("id"), "pull request comment id"
            ),
            node_id=self._nullable_string(payload.get("node_id"), "node_id"),
            body=self._nullable_string(payload.get("body"), "body"),
            author_login=author[0],
            author_github_id=author[1],
            author_type=author[2],
            author_association=self._nullable_string(
                payload.get("author_association"), "author_association"
            ),
            reactions=self._nullable_json_object(
                payload.get("reactions"), "reactions"
            ),
            github_url=self._required_string(
                payload, "html_url", "pull request comment"
            ),
            github_created_at=self._parse_datetime(
                payload.get("created_at"), "pull request comment created_at"
            ),
            github_updated_at=self._parse_datetime(
                payload.get("updated_at"), "pull request comment updated_at"
            ),
        )

    def _transform_pull_request_review(self, payload, pull_number):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid pull request review entry."
            )
        author = self._transform_actor(
            payload.get("user"), "pull request review"
        )
        return GitHubPullRequestReviewData(
            pull_request_number=pull_number,
            github_id=self._nonnegative_integer(
                payload.get("id"), "pull request review id"
            ),
            node_id=self._nullable_string(payload.get("node_id"), "node_id"),
            author_login=author[0],
            author_github_id=author[1],
            author_type=author[2],
            author_association=self._nullable_string(
                payload.get("author_association"), "author_association"
            ),
            body=self._nullable_string(payload.get("body"), "body"),
            state=self._required_string(
                payload, "state", "pull request review"
            ),
            commit_id=self._nullable_string(
                payload.get("commit_id"), "commit_id"
            ),
            submitted_at=self._parse_nullable_datetime(
                payload.get("submitted_at"), "review submitted_at"
            ),
            github_url=self._nullable_string(
                payload.get("html_url"), "html_url"
            ),
        )

    def _transform_pull_request_review_comment(self, payload, pull_number):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid pull request review comment entry."
            )
        author = self._transform_actor(
            payload.get("user"), "pull request review comment"
        )
        return GitHubPullRequestReviewCommentData(
            pull_request_number=pull_number,
            review_github_id=self._nullable_nonnegative_integer(
                payload.get("pull_request_review_id"),
                "pull request review id",
            ),
            github_id=self._nonnegative_integer(
                payload.get("id"), "pull request review comment id"
            ),
            node_id=self._nullable_string(payload.get("node_id"), "node_id"),
            body=self._nullable_string(payload.get("body"), "body"),
            author_login=author[0],
            author_github_id=author[1],
            author_type=author[2],
            author_association=self._nullable_string(
                payload.get("author_association"), "author_association"
            ),
            commit_id=self._nullable_string(
                payload.get("commit_id"), "commit_id"
            ),
            original_commit_id=self._nullable_string(
                payload.get("original_commit_id"), "original_commit_id"
            ),
            path=self._nullable_string(payload.get("path"), "path"),
            diff_hunk=self._nullable_string(
                payload.get("diff_hunk"), "diff_hunk"
            ),
            position=self._nullable_nonnegative_integer(
                payload.get("position"), "position"
            ),
            original_position=self._nullable_nonnegative_integer(
                payload.get("original_position"), "original_position"
            ),
            line=self._nullable_nonnegative_integer(
                payload.get("line"), "line"
            ),
            original_line=self._nullable_nonnegative_integer(
                payload.get("original_line"), "original_line"
            ),
            side=self._nullable_string(payload.get("side"), "side"),
            start_line=self._nullable_nonnegative_integer(
                payload.get("start_line"), "start_line"
            ),
            original_start_line=self._nullable_nonnegative_integer(
                payload.get("original_start_line"), "original_start_line"
            ),
            start_side=self._nullable_string(
                payload.get("start_side"), "start_side"
            ),
            in_reply_to_github_id=self._nullable_nonnegative_integer(
                payload.get("in_reply_to_id"), "in_reply_to_id"
            ),
            subject_type=self._nullable_string(
                payload.get("subject_type"), "subject_type"
            ),
            reactions=self._nullable_json_object(
                payload.get("reactions"), "reactions"
            ),
            github_url=self._required_string(
                payload, "html_url", "pull request review comment"
            ),
            github_created_at=self._parse_datetime(
                payload.get("created_at"),
                "pull request review comment created_at",
            ),
            github_updated_at=self._parse_datetime(
                payload.get("updated_at"),
                "pull request review comment updated_at",
            ),
        )

    def _transform_pull_request_branch(self, payload, branch_name):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                f"GitHub pull request data contains invalid {branch_name}."
            )
        repository = payload.get("repo")
        repository_full_name = None
        if repository is not None:
            if not isinstance(repository, dict):
                raise GitHubInvalidResponseError(
                    f"GitHub pull request data contains invalid {branch_name} repo."
                )
            repository_full_name = self._nullable_string(
                repository.get("full_name"),
                f"{branch_name} repository full_name",
            )
        return (
            self._required_string(payload, "ref", f"pull request {branch_name}"),
            self._required_string(payload, "sha", f"pull request {branch_name}"),
            repository_full_name,
        )

    def _transform_branch(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid branch entry."
            )
        commit = payload.get("commit")
        if not isinstance(commit, dict):
            raise GitHubInvalidResponseError(
                "GitHub branch data does not contain valid commit metadata."
            )
        return GitHubBranchData(
            name=self._required_string(payload, "name", "branch"),
            head_sha=self._required_string(commit, "sha", "branch commit"),
            head_commit_url=self._nullable_string(
                commit.get("url"), "branch commit url"
            ),
            protected=self._required_bool(
                payload.get("protected"), "branch protected"
            ),
            protection=self._nullable_json_object(
                payload.get("protection"), "branch protection"
            ),
            protection_url=self._nullable_string(
                payload.get("protection_url"), "branch protection_url"
            ),
        )

    def _transform_workflow(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid workflow entry."
            )
        return GitHubWorkflowData(
            github_id=self._positive_integer(
                payload.get("id"), "workflow id"
            ),
            node_id=self._nullable_string(
                payload.get("node_id"), "workflow node_id"
            ),
            name=self._required_string(payload, "name", "workflow"),
            path=self._required_string(payload, "path", "workflow"),
            state=self._required_string(payload, "state", "workflow"),
            github_url=self._required_string(payload, "url", "workflow"),
            html_url=self._nullable_string(
                payload.get("html_url"), "workflow html_url"
            ),
            badge_url=self._nullable_string(
                payload.get("badge_url"), "workflow badge_url"
            ),
            github_created_at=self._parse_datetime(
                payload.get("created_at"), "workflow created_at"
            ),
            github_updated_at=self._parse_datetime(
                payload.get("updated_at"), "workflow updated_at"
            ),
        )

    def _transform_workflow_run(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid workflow run entry."
            )
        actor_login, actor_github_id, _ = self._transform_actor(
            payload.get("actor"), "workflow run actor"
        )
        triggering_login, triggering_github_id, _ = self._transform_actor(
            payload.get("triggering_actor"),
            "workflow run triggering actor",
        )
        return GitHubWorkflowRunData(
            github_id=self._positive_integer(
                payload.get("id"), "workflow run id"
            ),
            node_id=self._nullable_string(
                payload.get("node_id"), "workflow run node_id"
            ),
            name=self._nullable_string(
                payload.get("name"), "workflow run name"
            ),
            display_title=self._required_string(
                payload, "display_title", "workflow run"
            ),
            run_number=self._positive_integer(
                payload.get("run_number"), "workflow run number"
            ),
            run_attempt=self._positive_integer(
                payload.get("run_attempt"), "workflow run attempt"
            ),
            event=self._required_string(payload, "event", "workflow run"),
            status=self._required_string(payload, "status", "workflow run"),
            conclusion=self._nullable_string(
                payload.get("conclusion"), "workflow run conclusion"
            ),
            workflow_github_id=self._positive_integer(
                payload.get("workflow_id"), "workflow run workflow_id"
            ),
            check_suite_id=self._nullable_nonnegative_integer(
                payload.get("check_suite_id"),
                "workflow run check_suite_id",
            ),
            check_suite_node_id=self._nullable_string(
                payload.get("check_suite_node_id"),
                "workflow run check_suite_node_id",
            ),
            head_branch=self._nullable_string(
                payload.get("head_branch"), "workflow run head_branch"
            ),
            head_sha=self._required_string(payload, "head_sha", "workflow run"),
            actor_login=actor_login,
            actor_github_id=actor_github_id,
            triggering_actor_login=triggering_login,
            triggering_actor_github_id=triggering_github_id,
            github_created_at=self._parse_datetime(
                payload.get("created_at"), "workflow run created_at"
            ),
            github_updated_at=self._parse_datetime(
                payload.get("updated_at"), "workflow run updated_at"
            ),
            run_started_at=self._parse_nullable_datetime(
                payload.get("run_started_at"),
                "workflow run run_started_at",
            ),
            github_url=self._required_string(payload, "url", "workflow run"),
            html_url=self._required_string(
                payload, "html_url", "workflow run"
            ),
            jobs_url=self._required_string(
                payload, "jobs_url", "workflow run"
            ),
            logs_url=self._required_string(
                payload, "logs_url", "workflow run"
            ),
            artifacts_url=self._required_string(
                payload, "artifacts_url", "workflow run"
            ),
            cancel_url=self._required_string(
                payload, "cancel_url", "workflow run"
            ),
            rerun_url=self._required_string(
                payload, "rerun_url", "workflow run"
            ),
        )

    def _transform_workflow_job(self, payload, run_github_id):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid workflow job entry."
            )
        steps_payload = payload.get("steps")
        if steps_payload is None:
            steps_payload = []
        if not isinstance(steps_payload, list):
            raise GitHubInvalidResponseError(
                "GitHub workflow job data contains invalid steps."
            )
        return GitHubWorkflowJobData(
            workflow_run_github_id=run_github_id,
            github_id=self._positive_integer(
                payload.get("id"), "workflow job id"
            ),
            node_id=self._nullable_string(
                payload.get("node_id"), "workflow job node_id"
            ),
            name=self._required_string(payload, "name", "workflow job"),
            status=self._required_string(payload, "status", "workflow job"),
            conclusion=self._nullable_string(
                payload.get("conclusion"), "workflow job conclusion"
            ),
            head_sha=self._required_string(
                payload, "head_sha", "workflow job"
            ),
            runner_id=self._nullable_nonnegative_integer(
                payload.get("runner_id"), "workflow job runner_id"
            ),
            runner_name=self._nullable_string(
                payload.get("runner_name"), "workflow job runner_name"
            ),
            runner_group_id=self._nullable_nonnegative_integer(
                payload.get("runner_group_id"),
                "workflow job runner_group_id",
            ),
            runner_group_name=self._nullable_string(
                payload.get("runner_group_name"),
                "workflow job runner_group_name",
            ),
            labels=self._json_list(
                payload.get("labels", []), "workflow job labels"
            ),
            started_at=self._parse_nullable_datetime(
                payload.get("started_at"), "workflow job started_at"
            ),
            completed_at=self._parse_nullable_datetime(
                payload.get("completed_at"), "workflow job completed_at"
            ),
            github_url=self._required_string(payload, "url", "workflow job"),
            html_url=self._required_string(
                payload, "html_url", "workflow job"
            ),
            steps=tuple(
                self._transform_workflow_step(step)
                for step in steps_payload
            ),
        )

    def _transform_workflow_step(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid workflow step entry."
            )
        return GitHubWorkflowStepData(
            number=self._positive_integer(
                payload.get("number"), "workflow step number"
            ),
            name=self._required_string(payload, "name", "workflow step"),
            status=self._required_string(payload, "status", "workflow step"),
            conclusion=self._nullable_string(
                payload.get("conclusion"), "workflow step conclusion"
            ),
            started_at=self._parse_nullable_datetime(
                payload.get("started_at"), "workflow step started_at"
            ),
            completed_at=self._parse_nullable_datetime(
                payload.get("completed_at"), "workflow step completed_at"
            ),
        )

    def _transform_workflow_artifact(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid workflow artifact entry."
            )
        workflow_run = payload.get("workflow_run")
        if not isinstance(workflow_run, dict):
            raise GitHubInvalidResponseError(
                "GitHub workflow artifact data does not contain a valid run."
            )
        return GitHubWorkflowArtifactData(
            workflow_run_github_id=self._positive_integer(
                workflow_run.get("id"),
                "workflow artifact run id",
            ),
            github_id=self._positive_integer(
                payload.get("id"), "workflow artifact id"
            ),
            node_id=self._nullable_string(
                payload.get("node_id"), "workflow artifact node_id"
            ),
            name=self._required_string(payload, "name", "workflow artifact"),
            size_in_bytes=self._nonnegative_integer(
                payload.get("size_in_bytes"),
                "workflow artifact size_in_bytes",
            ),
            expired=self._required_bool(
                payload.get("expired"), "workflow artifact expired"
            ),
            digest=self._nullable_string(
                payload.get("digest"), "workflow artifact digest"
            ),
            archive_download_url=self._required_string(
                payload,
                "archive_download_url",
                "workflow artifact",
            ),
            github_created_at=self._parse_datetime(
                payload.get("created_at"),
                "workflow artifact created_at",
            ),
            github_updated_at=self._parse_datetime(
                payload.get("updated_at"),
                "workflow artifact updated_at",
            ),
            expires_at=self._parse_nullable_datetime(
                payload.get("expires_at"),
                "workflow artifact expires_at",
            ),
        )

    def _transform_statistic_block(
        self,
        response,
        transformer,
        context,
    ):
        valid_states = {
            STATISTIC_AVAILABLE,
            STATISTIC_EMPTY,
            STATISTIC_PENDING,
            STATISTIC_UNAVAILABLE,
        }
        if response.state not in valid_states:
            raise GitHubInvalidResponseError(
                f"GitHub returned an invalid {context} state."
            )
        payload = None
        if response.state in {STATISTIC_AVAILABLE, STATISTIC_EMPTY}:
            payload = transformer(response.payload)
        return GitHubStatisticBlockData(
            state=response.state,
            payload=payload,
            http_status=response.http_status,
            detail=response.detail,
        )

    def _transform_commit_activity(self, payload):
        if not isinstance(payload, list):
            raise GitHubInvalidResponseError(
                "GitHub commit activity data must be a list."
            )
        for week in payload:
            if not isinstance(week, dict):
                raise GitHubInvalidResponseError(
                    "GitHub commit activity contains an invalid week."
                )
            self._nonnegative_integer(
                week.get("week"), "commit activity week"
            )
            self._nonnegative_integer(
                week.get("total"), "commit activity total"
            )
            days = week.get("days")
            if not isinstance(days, list) or len(days) != 7:
                raise GitHubInvalidResponseError(
                    "GitHub commit activity contains invalid daily data."
                )
            for value in days:
                self._nonnegative_integer(value, "commit activity day")
        return payload

    def _transform_code_frequency(self, payload):
        if not isinstance(payload, list):
            raise GitHubInvalidResponseError(
                "GitHub code frequency data must be a list."
            )
        for week in payload:
            if not isinstance(week, list) or len(week) != 3:
                raise GitHubInvalidResponseError(
                    "GitHub code frequency contains an invalid week."
                )
            for value in week:
                self._integer(value, "code frequency value")
        return payload

    def _transform_contributor_activity(self, payload):
        if not isinstance(payload, list):
            raise GitHubInvalidResponseError(
                "GitHub contributor activity data must be a list."
            )
        for contributor in payload:
            if not isinstance(contributor, dict):
                raise GitHubInvalidResponseError(
                    "GitHub contributor activity contains an invalid entry."
                )
            author = contributor.get("author")
            if author is not None and not isinstance(author, dict):
                raise GitHubInvalidResponseError(
                    "GitHub contributor activity contains an invalid author."
                )
            self._nonnegative_integer(
                contributor.get("total"), "contributor activity total"
            )
            weeks = contributor.get("weeks")
            if not isinstance(weeks, list):
                raise GitHubInvalidResponseError(
                    "GitHub contributor activity contains invalid weeks."
                )
            for week in weeks:
                if not isinstance(week, dict):
                    raise GitHubInvalidResponseError(
                        "GitHub contributor activity contains an invalid week."
                    )
                for field in ("w", "a", "d", "c"):
                    self._nonnegative_integer(
                        week.get(field),
                        f"contributor activity {field}",
                    )
        return payload

    def _transform_participation(self, payload):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub participation data must be an object."
            )
        for field in ("all", "owner"):
            values = payload.get(field)
            if not isinstance(values, list):
                raise GitHubInvalidResponseError(
                    f"GitHub participation contains invalid {field} data."
                )
            for value in values:
                self._nonnegative_integer(value, f"participation {field}")
        return payload

    def _transform_punch_card(self, payload):
        if not isinstance(payload, list):
            raise GitHubInvalidResponseError(
                "GitHub punch card data must be a list."
            )
        for entry in payload:
            if not isinstance(entry, list) or len(entry) != 3:
                raise GitHubInvalidResponseError(
                    "GitHub punch card contains an invalid entry."
                )
            day, hour, commits = entry
            self._nonnegative_integer(day, "punch card day")
            self._nonnegative_integer(hour, "punch card hour")
            self._nonnegative_integer(commits, "punch card commits")
            if day > 6 or hour > 23:
                raise GitHubInvalidResponseError(
                    "GitHub punch card contains an invalid day or hour."
                )
        return payload

    def _transform_actor(self, payload, context):
        if payload is None:
            return None, None, None
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                f"GitHub {context} data contains an invalid user."
            )
        github_id = payload.get("id")
        if github_id is not None:
            github_id = self._nonnegative_integer(
                github_id, f"{context} author id"
            )
        return (
            self._nullable_string(payload.get("login"), "author login"),
            github_id,
            self._nullable_string(payload.get("type"), "author type"),
        )

    def _issue_number_from_url(self, value):
        if not isinstance(value, str) or not value:
            raise GitHubInvalidResponseError(
                "GitHub issue comment data does not contain a valid issue_url."
            )
        try:
            issue_number = int(urlparse(value).path.rstrip("/").rsplit("/", 1)[-1])
        except (TypeError, ValueError) as exc:
            raise GitHubInvalidResponseError(
                "GitHub issue comment data contains an invalid issue_url."
            ) from exc
        return self._positive_integer(issue_number, "issue number")

    def _required_string(self, payload, field, context):
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                f"GitHub returned invalid {context} data."
            )
        value = payload.get(field)
        if not isinstance(value, str) or not value:
            raise GitHubInvalidResponseError(
                f"GitHub {context} data does not contain a valid {field}."
            )
        return value

    def _optional_string(self, value):
        return value if isinstance(value, str) else ""

    def _nonnegative_integer(self, value, field):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise GitHubInvalidResponseError(
                f"GitHub data contains invalid {field}."
            )
        return value

    def _integer(self, value, field):
        if isinstance(value, bool) or not isinstance(value, int):
            raise GitHubInvalidResponseError(
                f"GitHub data contains invalid {field}."
            )
        return value

    def _nullable_nonnegative_integer(self, value, field):
        if value is None:
            return None
        return self._nonnegative_integer(value, field)

    def _required_bool(self, value, field):
        if not isinstance(value, bool):
            raise GitHubInvalidResponseError(
                f"GitHub data contains invalid {field}."
            )
        return value

    def _nullable_bool(self, value, field):
        if value is None:
            return None
        return self._required_bool(value, field)

    def _positive_integer(self, value, field):
        value = self._nonnegative_integer(value, field)
        if value == 0:
            raise GitHubInvalidResponseError(
                f"GitHub data contains invalid {field}."
            )
        return value

    def _nullable_string(self, value, field):
        if value is None:
            return None
        if not isinstance(value, str):
            raise GitHubInvalidResponseError(
                f"GitHub data contains invalid {field}."
            )
        return value

    def _json_list(self, value, field):
        if not isinstance(value, list):
            raise GitHubInvalidResponseError(
                f"GitHub issue data contains invalid {field}."
            )
        return value

    def _nullable_json_object(self, value, field):
        if value is None:
            return None
        if not isinstance(value, dict):
            raise GitHubInvalidResponseError(
                f"GitHub data contains invalid {field}."
            )
        return value

    def _parse_datetime(self, value, field):
        if not isinstance(value, str):
            raise GitHubInvalidResponseError(
                f"GitHub data does not contain a valid {field}."
            )
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise GitHubInvalidResponseError(
                f"GitHub data contains an invalid {field}."
            ) from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed

    def _parse_nullable_datetime(self, value, field):
        if value is None:
            return None
        return self._parse_datetime(value, field)


def validate_repository_academic_context(
    project,
    repository,
    repository_context,
):
    if repository_context is None:
        return

    project_context = {
        "work_type": project.work_type,
        "collaboration_mode": project.collaboration_mode,
        "expected_contributors": project.expected_contributors,
    }
    manifest_context = {
        "work_type": repository_context.work_type,
        "collaboration_mode": repository_context.collaboration_mode,
        "expected_contributors": repository_context.expected_contributors,
    }
    mismatches = [
        field
        for field in manifest_context
        if manifest_context[field] != project_context[field]
    ]
    if not mismatches:
        return

    mismatch_list = ", ".join(mismatches)
    raise AcademicContextMismatchError(
        "Academic context mismatch for repository "
        f"{repository.owner}/{repository.name}. "
        f"Repository academic context: {manifest_context}. "
        f"Project {project.pk} academic context: {project_context}. "
        f"Mismatched fields: {mismatch_list}. Synchronization cancelled."
    )
