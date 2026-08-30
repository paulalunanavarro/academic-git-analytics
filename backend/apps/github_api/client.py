from collections.abc import Mapping
from dataclasses import dataclass
from time import sleep
from urllib.parse import quote

import requests


class GitHubAPIError(Exception):
    """Base exception for GitHub API failures."""


class GitHubNotFoundError(GitHubAPIError):
    pass


class GitHubAuthenticationError(GitHubAPIError):
    pass


class GitHubPermissionError(GitHubAPIError):
    pass


class GitHubRateLimitError(GitHubAPIError):
    pass


class GitHubInvalidResponseError(GitHubAPIError):
    pass


STATISTIC_AVAILABLE = "available"
STATISTIC_EMPTY = "empty"
STATISTIC_PENDING = "pending"
STATISTIC_UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class GitHubStatisticResponse:
    state: str
    payload: object | None
    http_status: int
    detail: str | None = None


class GitHubClient:
    base_url = "https://api.github.com"
    api_version = "2026-03-10"

    def __init__(
        self,
        token,
        session=None,
        timeout=30,
        statistics_attempts=3,
        statistics_retry_delay=0.25,
        sleeper=sleep,
    ):
        if statistics_attempts < 1:
            raise ValueError("statistics_attempts must be at least 1.")
        self.session = session or requests.Session()
        self.timeout = timeout
        self.statistics_attempts = statistics_attempts
        self.statistics_retry_delay = statistics_retry_delay
        self.sleeper = sleeper
        self.headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": self.api_version,
            "User-Agent": "TFG-Git-Analytics",
        }
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def get_repository(self, owner, repository):
        return self._get_json(self._repository_path(owner, repository))

    def get_repository_file(self, owner, repository, path, ref=None):
        encoded_path = quote(path.strip("/"), safe="/")
        repository_path = self._repository_path(owner, repository)
        params = {"ref": ref} if ref else None
        response = self._request(
            self._url(f"{repository_path}/contents/{encoded_path}"),
            params=params,
            headers={"Accept": "application/vnd.github.raw+json"},
        )
        content = response.content
        if not isinstance(content, bytes):
            raise GitHubInvalidResponseError(
                "GitHub returned invalid repository file content."
            )
        return content

    def iter_contributors(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/contributors",
            params={"anon": "1"},
        )

    def get_user(self, username):
        return self._get_json(f"/users/{quote(username, safe='')}")

    def iter_commits(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/commits"
        )

    def iter_issues(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/issues",
            params={"state": "all"},
        )

    def iter_issue_comments(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/issues/comments"
        )

    def iter_pull_requests(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/pulls",
            params={"state": "all"},
        )

    def get_pull_request(self, owner, repository, pull_number):
        return self._get_json(
            f"{self._repository_path(owner, repository)}/pulls/"
            f"{quote(str(pull_number), safe='')}"
        )

    def iter_pull_request_reviews(self, owner, repository, pull_number):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/pulls/"
            f"{quote(str(pull_number), safe='')}/reviews"
        )

    def iter_pull_request_review_comments(
        self, owner, repository, pull_number
    ):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/pulls/"
            f"{quote(str(pull_number), safe='')}/comments"
        )

    def iter_branches(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/branches"
        )

    def iter_workflows(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/actions/workflows",
            collection_key="workflows",
        )

    def iter_workflow_runs(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/actions/runs",
            collection_key="workflow_runs",
        )

    def iter_workflow_jobs(self, owner, repository, run_id):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/actions/runs/"
            f"{quote(str(run_id), safe='')}/jobs",
            params={"filter": "latest"},
            collection_key="jobs",
        )

    def iter_workflow_artifacts(self, owner, repository):
        yield from self._paginate(
            f"{self._repository_path(owner, repository)}/actions/artifacts",
            collection_key="artifacts",
        )

    def get_commit_activity(self, owner, repository):
        return self._get_repository_statistic(
            owner,
            repository,
            "commit_activity",
            empty_payload=[],
        )

    def get_code_frequency(self, owner, repository):
        return self._get_repository_statistic(
            owner,
            repository,
            "code_frequency",
            empty_payload=[],
            allow_unavailable=True,
        )

    def get_contributor_activity(self, owner, repository):
        return self._get_repository_statistic(
            owner,
            repository,
            "contributors",
            empty_payload=[],
        )

    def get_participation(self, owner, repository):
        return self._get_repository_statistic(
            owner,
            repository,
            "participation",
            empty_payload={"all": [], "owner": []},
        )

    def get_punch_card(self, owner, repository):
        return self._get_repository_statistic(
            owner,
            repository,
            "punch_card",
            empty_payload=[],
        )

    def get_commit(self, owner, repository, sha):
        path = f"{self._repository_path(owner, repository)}/commits/{quote(sha, safe='')}"
        response = self._request(self._url(path), params={"per_page": 100})
        commit = self._decode_object(response)
        files = commit.get("files") or []
        if not isinstance(files, list):
            raise GitHubInvalidResponseError(
                "GitHub commit data contains an invalid files list."
            )
        files = list(files)

        next_url = response.links.get("next", {}).get("url")
        while next_url:
            response = self._request(next_url)
            page = self._decode_object(response)
            page_files = page.get("files") or []
            if not isinstance(page_files, list):
                raise GitHubInvalidResponseError(
                    "GitHub commit data contains an invalid files list."
                )
            files.extend(page_files)
            next_url = response.links.get("next", {}).get("url")

        commit["files"] = files
        return commit

    def _repository_path(self, owner, repository):
        return f"/repos/{quote(owner, safe='')}/{quote(repository, safe='')}"

    def _get_repository_statistic(
        self,
        owner,
        repository,
        statistic,
        *,
        empty_payload,
        allow_unavailable=False,
    ):
        url = self._url(
            f"{self._repository_path(owner, repository)}/stats/{statistic}"
        )
        accepted_statuses = {422} if allow_unavailable else set()
        for attempt in range(self.statistics_attempts):
            response = self._request(
                url,
                accepted_statuses=accepted_statuses,
            )
            if response.status_code == 200:
                return GitHubStatisticResponse(
                    state=STATISTIC_AVAILABLE,
                    payload=self._decode_json(response),
                    http_status=200,
                )
            if response.status_code == 202:
                if attempt + 1 < self.statistics_attempts:
                    self.sleeper(self.statistics_retry_delay)
                    continue
                return GitHubStatisticResponse(
                    state=STATISTIC_PENDING,
                    payload=None,
                    http_status=202,
                    detail="GitHub is still computing this statistic.",
                )
            if response.status_code == 204:
                return GitHubStatisticResponse(
                    state=STATISTIC_EMPTY,
                    payload=empty_payload,
                    http_status=204,
                )
            if response.status_code == 422 and allow_unavailable:
                return GitHubStatisticResponse(
                    state=STATISTIC_UNAVAILABLE,
                    payload=None,
                    http_status=422,
                    detail=self._error_message(response),
                )
            raise GitHubInvalidResponseError(
                "GitHub returned an unexpected repository statistics status."
            )

        raise AssertionError("Statistics retry loop ended unexpectedly.")

    def _paginate(self, path, params=None, collection_key=None):
        url = self._url(path)
        params = {"per_page": 100, **(params or {})}

        while url:
            response = self._request(url, params=params)
            payload = self._decode_json(response)
            if collection_key is not None:
                if not isinstance(payload, dict):
                    raise GitHubInvalidResponseError(
                        "GitHub returned an invalid paginated response."
                    )
                payload = payload.get(collection_key)
            if not isinstance(payload, list):
                raise GitHubInvalidResponseError(
                    "GitHub returned an invalid paginated response."
                )

            yield from payload
            url = response.links.get("next", {}).get("url")
            params = None

    def _get_json(self, path):
        response = self._request(self._url(path))
        return self._decode_object(response)

    def _decode_object(self, response):
        payload = self._decode_json(response)
        if not isinstance(payload, dict):
            raise GitHubInvalidResponseError(
                "GitHub returned an invalid object response."
            )
        return dict(payload)

    def _request(
        self,
        url,
        params=None,
        headers=None,
        accepted_statuses=(),
    ):
        request_headers = {**self.headers, **(headers or {})}
        try:
            response = self.session.get(
                url,
                headers=request_headers,
                params=params,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise GitHubAPIError(f"Could not connect to GitHub: {exc}") from exc

        if (
            200 <= response.status_code < 300
            or response.status_code in accepted_statuses
        ):
            return response

        message = self._error_message(response)
        if response.status_code == 401:
            raise GitHubAuthenticationError(
                f"GitHub rejected the token: {message}"
            )
        if response.status_code == 404:
            raise GitHubNotFoundError(
                f"GitHub repository or resource not found: {message}"
            )
        if response.status_code in (403, 429):
            rate_limited = (
                response.headers.get("X-RateLimit-Remaining") == "0"
                or "rate limit" in message.lower()
            )
            if rate_limited:
                raise GitHubRateLimitError(f"GitHub rate limit exceeded: {message}")
            raise GitHubPermissionError(f"GitHub denied access: {message}")

        raise GitHubAPIError(
            f"Unexpected GitHub HTTP error {response.status_code}: {message}"
        )

    def _decode_json(self, response):
        try:
            return response.json()
        except ValueError as exc:
            raise GitHubInvalidResponseError(
                "GitHub returned a response that is not valid JSON."
            ) from exc

    def _error_message(self, response):
        try:
            payload = response.json()
        except ValueError:
            return response.reason or "No error details were provided."

        if isinstance(payload, Mapping):
            message = payload.get("message")
            if isinstance(message, str) and message:
                return message
        return response.reason or "No error details were provided."

    def _url(self, path):
        if path.startswith("http://") or path.startswith("https://"):
            return path
        return f"{self.base_url}/{path.lstrip('/')}"
