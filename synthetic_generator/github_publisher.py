from collections.abc import Mapping
from dataclasses import dataclass, field
import os
from pathlib import Path
import re

import requests

from .generator import VALID_NAME
from .git_manager import GitCommandError, GitManager


ORGANIZATION_NAME = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$"
)


class PublicationError(Exception):
    pass


class PublicationConfigurationError(PublicationError):
    pass


class RemoteRepositoryExistsError(PublicationError):
    pass


class GitHubPublicationAPIError(PublicationError):
    pass


@dataclass(frozen=True)
class PublicationConfig:
    organization: str
    token: str = field(repr=False)

    @classmethod
    def from_environment(cls, environ=None):
        environment = os.environ if environ is None else environ
        organization = environment.get("GITHUB_ORG", "").strip()
        token = environment.get("GITHUB_GENERATOR_TOKEN", "").strip()

        if not organization:
            raise PublicationConfigurationError(
                "GITHUB_ORG is not configured in the environment."
            )
        if not ORGANIZATION_NAME.fullmatch(organization):
            raise PublicationConfigurationError(
                "GITHUB_ORG is not a valid GitHub organization name."
            )
        if not token:
            raise PublicationConfigurationError(
                "GITHUB_GENERATOR_TOKEN is not configured in the environment."
            )
        return cls(organization=organization, token=token)


@dataclass(frozen=True)
class RemoteRepository:
    organization: str
    name: str
    html_url: str
    clone_url: str
    private: bool


class GitHubOrganizationClient:
    base_url = "https://api.github.com"
    api_version = "2026-03-10"

    def __init__(self, config, session=None, timeout=30):
        self.config = config
        self.session = session or requests.Session()
        self.timeout = timeout
        self.headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {config.token}",
            "X-GitHub-Api-Version": self.api_version,
            "User-Agent": "TFG-Synthetic-Repository-Generator",
        }

    def create_private_repository(self, repository_name):
        self._validate_repository_name(repository_name)
        existing = self._get_repository(repository_name)
        if existing is not None:
            raise RemoteRepositoryExistsError(
                f"Remote repository already exists: "
                f"{self.config.organization}/{repository_name}"
            )

        response = self._request(
            "POST",
            f"/orgs/{self.config.organization}/repos",
            json={
                "name": repository_name,
                "private": True,
                "auto_init": False,
            },
        )
        if response.status_code == 422:
            message = self._error_message(response)
            if "already exists" in message.lower():
                raise RemoteRepositoryExistsError(
                    f"Remote repository already exists: "
                    f"{self.config.organization}/{repository_name}"
                )
        self._raise_for_error(response, expected_status=201)
        payload = self._decode_object(response)

        if payload.get("private") is not True:
            raise GitHubPublicationAPIError(
                "GitHub did not confirm that the created repository is private."
            )

        html_url = payload.get("html_url")
        if not isinstance(html_url, str) or not html_url:
            raise GitHubPublicationAPIError(
                "GitHub returned an invalid repository URL."
            )

        return RemoteRepository(
            organization=self.config.organization,
            name=repository_name,
            html_url=html_url,
            clone_url=(
                f"https://github.com/{self.config.organization}/"
                f"{repository_name}.git"
            ),
            private=True,
        )

    def _get_repository(self, repository_name):
        response = self._request(
            "GET",
            f"/repos/{self.config.organization}/{repository_name}",
        )
        if response.status_code == 404:
            return None
        self._raise_for_error(response, expected_status=200)
        return self._decode_object(response)

    def _validate_repository_name(self, repository_name):
        if (
            not isinstance(repository_name, str)
            or not repository_name
            or len(repository_name) > 100
            or not VALID_NAME.fullmatch(repository_name)
        ):
            raise PublicationConfigurationError(
                "Repository name is not valid for publication."
            )

    def _request(self, method, path, **kwargs):
        url = f"{self.base_url}/{path.lstrip('/')}"
        try:
            return self.session.request(
                method,
                url,
                headers=self.headers,
                timeout=self.timeout,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise GitHubPublicationAPIError(
                f"Could not connect to GitHub: {exc}"
            ) from exc

    def _raise_for_error(self, response, expected_status):
        if response.status_code == expected_status:
            return

        message = self._error_message(response)
        if response.status_code == 401:
            raise GitHubPublicationAPIError(
                f"GitHub rejected GITHUB_GENERATOR_TOKEN: {message}"
            )
        if response.status_code == 403:
            if (
                response.headers.get("X-RateLimit-Remaining") == "0"
                or "rate limit" in message.lower()
            ):
                raise GitHubPublicationAPIError(
                    f"GitHub rate limit exceeded: {message}"
                )
            raise GitHubPublicationAPIError(
                f"GitHub denied repository publication: {message}"
            )
        raise GitHubPublicationAPIError(
            f"Unexpected GitHub HTTP error {response.status_code}: {message}"
        )

    def _decode_object(self, response):
        try:
            payload = response.json()
        except ValueError as exc:
            raise GitHubPublicationAPIError(
                "GitHub returned a response that is not valid JSON."
            ) from exc
        if not isinstance(payload, dict):
            raise GitHubPublicationAPIError(
                "GitHub returned an invalid repository response."
            )
        return payload

    def _error_message(self, response):
        try:
            payload = response.json()
        except ValueError:
            return response.reason or "No error details were provided."

        if not isinstance(payload, Mapping):
            return response.reason or "No error details were provided."

        message = payload.get("message")
        details = []
        errors = payload.get("errors")
        if isinstance(errors, list):
            for error in errors:
                if isinstance(error, str):
                    details.append(error)
                elif isinstance(error, Mapping):
                    detail = error.get("message")
                    if isinstance(detail, str):
                        details.append(detail)

        parts = []
        if isinstance(message, str) and message:
            parts.append(message)
        parts.extend(details)
        return ": ".join(parts) or response.reason or "No error details were provided."


class GitHubPublisher:
    def __init__(self, config, client=None, git_manager_factory=GitManager):
        self.config = config
        self.client = client or GitHubOrganizationClient(config)
        self.git_manager_factory = git_manager_factory

    def publish(self, repository_path, repository_name):
        repository_path = Path(repository_path).resolve()
        if not (repository_path / ".git").is_dir():
            raise PublicationError(
                f"Local path is not a Git repository: {repository_path}"
            )

        remote_repository = self.client.create_private_repository(repository_name)
        git = self.git_manager_factory(repository_path)
        try:
            git.add_remote("origin", remote_repository.clone_url)
            git.push("origin", "main", self.config.token)
        except GitCommandError as exc:
            raise PublicationError(
                f"Remote repository was created at {remote_repository.html_url}, "
                f"but Git publication failed: {exc}"
            ) from exc

        return remote_repository
