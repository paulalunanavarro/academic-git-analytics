import base64
import os
import subprocess


class GitCommandError(Exception):
    pass


class GitManager:
    def __init__(self, repository_path):
        self.repository_path = repository_path

    @staticmethod
    def ensure_available():
        try:
            completed = subprocess.run(
                ["git", "--version"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as exc:
            raise GitCommandError("Git executable is not available.") from exc
        if completed.returncode != 0:
            raise GitCommandError("Git executable could not be run.")

    def initialize(self):
        self._run("init", "--initial-branch=main")

    def commit_all(self, message, contributor, committed_at):
        self._run("add", "--all")
        git_date = committed_at.isoformat()
        environment = {
            "GIT_AUTHOR_NAME": contributor.name,
            "GIT_AUTHOR_EMAIL": contributor.email,
            "GIT_AUTHOR_DATE": git_date,
            "GIT_COMMITTER_NAME": contributor.name,
            "GIT_COMMITTER_EMAIL": contributor.email,
            "GIT_COMMITTER_DATE": git_date,
        }
        self._run("commit", "--no-gpg-sign", "--message", message, env=environment)

    def add_remote(self, name, url):
        self._run("remote", "add", name, url)

    def get_remote_url(self, name):
        return self._run("remote", "get-url", name)

    def push(self, remote, branch, token):
        if not token:
            raise GitCommandError("A GitHub token is required to push.")

        credentials = base64.b64encode(
            f"x-access-token:{token}".encode("utf-8")
        ).decode("ascii")
        environment = {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {credentials}",
            "GIT_TERMINAL_PROMPT": "0",
        }
        self._run("push", "--set-upstream", remote, branch, env=environment)

    def _run(self, *arguments, env=None):
        command_environment = os.environ.copy()
        if env:
            command_environment.update(env)

        try:
            completed = subprocess.run(
                ["git", *arguments],
                cwd=self.repository_path,
                env=command_environment,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as exc:
            raise GitCommandError("Git executable is not available.") from exc

        if completed.returncode != 0:
            details = completed.stderr.strip() or completed.stdout.strip()
            raise GitCommandError(
                f"Git command failed ({' '.join(arguments)}): {details}"
            )
        return completed.stdout.strip()
