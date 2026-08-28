from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json

from .client import GitHubInvalidResponseError, GitHubNotFoundError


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
class GitHubRepositorySnapshot:
    repository: GitHubRepositoryData
    contributors: tuple[GitHubContributorData, ...]
    commits: tuple[GitHubCommitData, ...]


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
        return GitHubRepositorySnapshot(
            repository=repository_data,
            contributors=contributors,
            commits=tuple(commits),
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
        if not isinstance(value, int) or value < 0:
            raise GitHubInvalidResponseError(
                f"GitHub commit data contains invalid {field}."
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
