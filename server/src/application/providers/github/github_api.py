from typing import Any

from .github_client import GithubClient
from .schema import GitHubRepository, GithubPullRequest


class GithubApi(GithubClient):
    def __init__(self, environment_variables: dict[str, str], app_permissions: dict[str, str] | None = None):
        super().__init__(environment_variables)
        self.app_permissions = app_permissions

    async def get_repo(self, org: str, repo: str) -> GitHubRepository:
        """
        Fetches a specific repository for a given organization.

        Args:
            org (str): The organization name.
            repo (str): The repository name.

        Returns:
            GitHubRepository: The repository details.
        """
        response = await self.get(f"repos/{org}/{repo}")
        if not response.values:
            raise ValueError(f"Repository {org}/{repo} not found.")

        values = response.values
        if self.app_permissions is not None and isinstance(values, dict):
            # GitHub reports every repository permission as false for App installation tokens
            values = {**values, "permissions": self.installation_repo_permissions()}
        return GitHubRepository.model_validate(values)

    def installation_repo_permissions(self) -> dict[str, bool]:
        permissions = self.app_permissions or {}
        return {
            "admin": permissions.get("administration") == "write",
            "maintain": False,
            "push": permissions.get("contents") == "write",
            "triage": permissions.get("issues") == "write" or permissions.get("pull_requests") == "write",
            "pull": True,
        }

    async def get_pull_requests(
        self, org: str, repo: str, params: dict[str, Any] | None = None
    ) -> list[GithubPullRequest]:
        """
        Fetches pull requests for a given repository.

        Args:
            org (str): The organization name.
            repo (str): The repository name.

        Returns:
            list[dict[str, Any]]: A list of pull requests in the repository.
        """
        if params is None:
            response = await self.get(f"repos/{org}/{repo}/pulls")
        else:
            response = await self.get(f"repos/{org}/{repo}/pulls", params=params)

        if response.values:
            assert isinstance(response.values, list), "Expected a list of pull requests"
            return [GithubPullRequest.model_validate(pr) for pr in response.values]
        return []

    async def get_pull_request(
        self, org: str, repo: str, pr_number: int | None = None, base: str | None = None, head: str | None = None
    ) -> GithubPullRequest | None:
        """
        Fetches a specific pull request from the repository.

        Args:
            org (str): The organization name.
            repo (str): The repository name.
            pr_number (int | None): The pull request number. If None, fetches the latest PR.
            base (str | None): The base branch for the pull request. Optional.
            head (str | None): The head branch for the pull request. Optional.

        Returns:
            GithubPullRequest: The pull request details.
            None: If no pull request matches the criteria.
        """
        if pr_number is not None:
            response = await self.get(f"repos/{org}/{repo}/pulls/{pr_number}")
            return GithubPullRequest.model_validate(response.values)
        elif base is not None and head is not None:
            # If pr_number is None, fetch the latest pull request
            pulls = await self.get_pull_requests(
                org, repo, params={"state": "open", "sort": "created", "direction": "desc"}
            )
            if pulls:
                for pr in pulls:
                    if pr.base.ref == base and pr.head.ref == head:
                        return pr
        return None

    async def create_pull_request(
        self,
        org: str,
        repo: str,
        title: str,
        body: str,
        head: str,
        base: str = "main",
    ) -> bool:
        """
        Creates a pull request in the specified repository.

        Args:
            org (str): The organization name.
            repo (str): The repository name.
            title (str): The title of the pull request.
            body (str): The body of the pull request.
            head (str): The branch to merge from.
            base (str): The branch to merge into. Defaults to "main".

        Returns:
            GithubPullRequest: The created pull request details.
        """
        data = {
            "title": title,
            "body": body,
            "head": head,
            "base": base,
        }
        response = await self.post(f"repos/{org}/{repo}/pulls", data=data)
        if response.status_code == 201:
            return True

        return False

    async def close_pull_request(self, org: str, repo: str, pr_object: GithubPullRequest) -> bool:
        """
        Cancels a pull request in the specified repository.

        Args:
            org (str): The organization name.
            repo (str): The repository name.
            pr_object (GithubPullRequest): The pull request object to close.

        Returns:
            bool: True if the pull request was successfully closed, False otherwise.
        """
        response = await self.patch(f"repos/{org}/{repo}/pulls/{pr_object.number}", data={"state": "closed"})
        return response.status_code == 200

    async def merge_pull_request(
        self, org: str, repo: str, pr_object: GithubPullRequest, commit_message: str = "Merging pull request"
    ) -> bool:
        """
        Merges a pull request in the specified repository.

        Args:
            org (str): The organization name.
            repo (str): The repository name.
            pr_object (GithubPullRequest): The pull request object to merge.
            commit_message (str): The commit message for the merge. Defaults to "Merging pull request".

        Returns:
            bool: True if the pull request was successfully merged, False otherwise.
        """
        data = {"commit_message": commit_message}
        response = await self.put(f"repos/{org}/{repo}/pulls/{pr_object.number}/merge", data=data)
        return response.status_code == 200
