from datetime import date
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from synthetic_generator.__main__ import main
from synthetic_generator.generator import AcademicContext, CommitGeneration
from synthetic_generator.github_publisher import (
    GitHubOrganizationClient,
    GitHubPublicationAPIError,
    GitHubPublisher,
    PublicationConfig,
    PublicationConfigurationError,
    PublicationError,
    RemoteRepository,
    RemoteRepositoryExistsError,
)
from synthetic_generator.git_manager import GitCommandError, GitManager


class ResponseStub:
    def __init__(self, status_code, payload=None, *, reason="", headers=None):
        self.status_code = status_code
        self.payload = payload
        self.reason = reason
        self.headers = headers or {}

    def json(self):
        if isinstance(self.payload, ValueError):
            raise self.payload
        return self.payload


class PublicationConfigTests(unittest.TestCase):
    def test_rejects_missing_organization(self):
        with self.assertRaisesRegex(PublicationConfigurationError, "GITHUB_ORG"):
            PublicationConfig.from_environment(
                {"GITHUB_GENERATOR_TOKEN": "generator-token"}
            )

    def test_rejects_missing_generator_token(self):
        with self.assertRaisesRegex(
            PublicationConfigurationError, "GITHUB_GENERATOR_TOKEN"
        ):
            PublicationConfig.from_environment({"GITHUB_ORG": "example-org"})


class GitHubOrganizationClientTests(unittest.TestCase):
    def setUp(self):
        self.config = PublicationConfig("example-org", "generator-token")
        self.session = Mock()
        self.client = GitHubOrganizationClient(self.config, session=self.session)

    def test_creates_private_empty_repository(self):
        self.session.request.side_effect = [
            ResponseStub(404, {"message": "Not Found"}),
            ResponseStub(
                201,
                {
                    "private": True,
                    "html_url": (
                        "https://github.com/example-org/synthetic-balanced-01"
                    ),
                },
            ),
        ]

        repository = self.client.create_private_repository(
            "synthetic-balanced-01"
        )

        self.assertEqual(
            repository.clone_url,
            "https://github.com/example-org/synthetic-balanced-01.git",
        )
        post_call = self.session.request.call_args_list[1]
        self.assertEqual(post_call.args[0], "POST")
        self.assertEqual(
            post_call.kwargs["json"],
            {
                "name": "synthetic-balanced-01",
                "private": True,
                "auto_init": False,
            },
        )

    def test_rejects_existing_remote_repository_without_posting(self):
        self.session.request.return_value = ResponseStub(
            200,
            {"name": "synthetic-balanced-01"},
        )

        with self.assertRaisesRegex(
            RemoteRepositoryExistsError, "already exists"
        ):
            self.client.create_private_repository("synthetic-balanced-01")

        self.assertEqual(self.session.request.call_count, 1)

    def test_reports_api_failure(self):
        self.session.request.return_value = ResponseStub(
            500,
            {"message": "Internal Server Error"},
        )

        with self.assertRaisesRegex(
            GitHubPublicationAPIError, "HTTP error 500"
        ):
            self.client.create_private_repository("synthetic-balanced-01")


class GitHubPublisherTests(unittest.TestCase):
    def test_creates_remote_and_pushes_main(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            repository_path = Path(temporary_directory)
            (repository_path / ".git").mkdir()
            remote = self._remote()
            client = Mock()
            client.create_private_repository.return_value = remote
            git = Mock()
            factory = Mock(return_value=git)
            config = PublicationConfig("example-org", "generator-token")

            result = GitHubPublisher(config, client, factory).publish(
                repository_path,
                "synthetic-balanced-01",
            )

            self.assertEqual(result, remote)
            git.add_remote.assert_called_once_with("origin", remote.clone_url)
            git.push.assert_called_once_with("origin", "main", "generator-token")

    def test_reports_push_failure_and_keeps_remote_url_visible(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            repository_path = Path(temporary_directory)
            (repository_path / ".git").mkdir()
            remote = self._remote()
            client = Mock()
            client.create_private_repository.return_value = remote
            git = Mock()
            git.push.side_effect = GitCommandError("push rejected")
            config = PublicationConfig("example-org", "generator-token")

            with self.assertRaisesRegex(
                PublicationError,
                "https://github.com/example-org/synthetic-balanced-01",
            ):
                GitHubPublisher(config, client, Mock(return_value=git)).publish(
                    repository_path,
                    "synthetic-balanced-01",
                )

    def _remote(self):
        return RemoteRepository(
            organization="example-org",
            name="synthetic-balanced-01",
            html_url="https://github.com/example-org/synthetic-balanced-01",
            clone_url="https://github.com/example-org/synthetic-balanced-01.git",
            private=True,
        )


class GitManagerPublicationTests(unittest.TestCase):
    def test_token_is_ephemeral_and_remote_url_contains_no_credentials(self):
        remote_url = "https://github.com/example-org/synthetic-balanced-01.git"
        token = "secret-generator-token"

        with tempfile.TemporaryDirectory() as temporary_directory:
            manager = GitManager(Path(temporary_directory))
            manager.initialize()
            manager.add_remote("origin", remote_url)

            self.assertEqual(manager.get_remote_url("origin"), remote_url)
            git_config = (Path(temporary_directory) / ".git" / "config").read_text(
                encoding="utf-8"
            )
            self.assertNotIn(token, git_config)

            with patch.object(manager, "_run") as run:
                manager.push("origin", "main", token)

            arguments = run.call_args.args
            environment = run.call_args.kwargs["env"]
            self.assertNotIn(token, " ".join(arguments))
            self.assertEqual(environment["GIT_CONFIG_KEY_0"], "http.extraHeader")
            self.assertNotIn(token, environment["GIT_CONFIG_VALUE_0"])
            self.assertEqual(environment["GIT_TERMINAL_PROMPT"], "0")


class GeneratorCommandTests(unittest.TestCase):
    def test_without_publish_only_generates_locally(self):
        result = SimpleNamespace(
            name="local-only",
            template="generic_python",
            scenario="balanced",
            contributor_count=2,
            commit_count=3,
            duration_days=4,
            academic_context=AcademicContext("assignment", "group", 2, 2),
            commit_generation=CommitGeneration(
                mode="fixed",
                requested=3,
                generated=3,
            ),
            path=Path("synthetic_generator/output/local-only"),
        )
        arguments = [
            "generate",
            "--name",
            "local-only",
            "--scenario",
            "balanced",
            "--contributors",
            "2",
            "--commits",
            "3",
            "--days",
            "4",
            "--start-date",
            date(2026, 3, 1).isoformat(),
        ]

        with (
            patch(
                "synthetic_generator.__main__.SyntheticRepositoryGenerator"
            ) as generator_class,
            patch("synthetic_generator.__main__.GitHubPublisher") as publisher,
            patch("synthetic_generator.__main__.load_dotenv") as load_environment,
            patch("sys.stdout", new_callable=StringIO) as output,
        ):
            generator_class.return_value.generate.return_value = result
            main(arguments)

        generator_class.return_value.generate.assert_called_once()
        publisher.assert_not_called()
        load_environment.assert_not_called()
        self.assertIn("Repositorio sintético generado correctamente.", output.getvalue())
        self.assertNotIn("Repositorio remoto creado", output.getvalue())

    def test_publish_remains_compatible_with_random_commit_range(self):
        result = SimpleNamespace(
            name="aii-published",
            template="aii_django_retrieval",
            scenario="last_minute",
            contributor_count=4,
            commit_count=27,
            duration_days=14,
            academic_context=AcademicContext("assignment", "group", 4, 4),
            commit_generation=CommitGeneration(
                mode="random_range",
                minimum=20,
                maximum=30,
                generated=27,
            ),
            path=Path("synthetic_generator/output/aii-published"),
        )
        remote = RemoteRepository(
            organization="example-org",
            name="aii-published",
            html_url="https://github.com/example-org/aii-published",
            clone_url="https://github.com/example-org/aii-published.git",
            private=True,
        )
        arguments = [
            "generate",
            "--name",
            "aii-published",
            "--template",
            "aii_django_retrieval",
            "--scenario",
            "last_minute",
            "--contributors",
            "4",
            "--commits-range",
            "20",
            "30",
            "--days",
            "14",
            "--start-date",
            "2026-03-01",
            "--work-type",
            "assignment",
            "--collaboration-mode",
            "group",
            "--expected-contributors",
            "4",
            "--publish",
        ]
        publication_config = PublicationConfig("example-org", "generator-token")

        with (
            patch(
                "synthetic_generator.__main__.SyntheticRepositoryGenerator"
            ) as generator_class,
            patch("synthetic_generator.__main__.GitHubPublisher") as publisher_class,
            patch(
                "synthetic_generator.__main__.PublicationConfig.from_environment",
                return_value=publication_config,
            ),
            patch("synthetic_generator.__main__.load_dotenv"),
            patch("sys.stdout", new_callable=StringIO),
        ):
            generator_class.return_value.generate.return_value = result
            publisher_class.return_value.publish.return_value = remote
            main(arguments)

        generated_config = generator_class.return_value.generate.call_args.args[0]
        self.assertEqual(generated_config.template, "aii_django_retrieval")
        self.assertEqual(generated_config.scenario, "last_minute")
        self.assertEqual(generated_config.work_type, "assignment")
        self.assertEqual(generated_config.collaboration_mode, "group")
        self.assertEqual(generated_config.expected_contributors, 4)
        self.assertIsNone(generated_config.commit_count)
        self.assertEqual(generated_config.commit_range, (20, 30))
        publisher_class.return_value.publish.assert_called_once_with(
            result.path,
            result.name,
        )


if __name__ == "__main__":
    unittest.main()
