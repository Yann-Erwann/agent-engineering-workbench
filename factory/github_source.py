"""Read public pull requests through the GitHub CLI."""

import json
import re
import subprocess
from typing import Any


_GRAPHQL_FIELDS = {
    "number": "number",
    "title": "title",
    "state": "state",
    "draft": "draft: isDraft",
}
SUPPORTED_FIELDS = frozenset(_GRAPHQL_FIELDS)
_REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
_HTTP_STATUS = re.compile(rb"\bHTTP ([45][0-9]{2})\b")


def _gh_api(args: list[str]) -> tuple[dict[str, Any], int]:
    try:
        response = subprocess.run(
            ["gh", "api", "--hostname", "github.com", *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=30,
        )
    except FileNotFoundError as error:
        raise ValueError("GitHub CLI (gh) must be installed") from error
    except subprocess.TimeoutExpired as error:
        raise ValueError("GitHub did not respond within 30 seconds") from error

    if response.returncode:
        status = _HTTP_STATUS.search(response.stderr)
        detail = f" (HTTP {status.group(1).decode('ascii')})" if status else ""
        raise ValueError(f"GitHub API request failed{detail}")

    try:
        payload = json.loads(response.stdout)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("GitHub returned invalid JSON") from error
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("GitHub did not return a valid result")
    return payload, len(response.stdout)


def _fetch_projection(
    owner: str, repository: str, number: int, fields: list[str]
) -> tuple[dict[str, Any], int]:
    selection = " ".join(_GRAPHQL_FIELDS[field] for field in fields)
    query = (
        "query($owner: String!, $repo: String!, $number: Int!) {"
        "  repository(owner: $owner, name: $repo) {"
        "    visibility"
        f"   pullRequest(number: $number) {{ {selection} }}"
        "  }"
        "}"
    )
    payload, byte_count = _gh_api([
        "graphql",
        "--method", "POST",
        "-f", f"query={query}",
        "-f", f"owner={owner}",
        "-f", f"repo={repository}",
        "-F", f"number={number}",
    ])
    try:
        repo = payload["data"]["repository"]
        if repo["visibility"] != "PUBLIC":
            raise ValueError("The benchmark accepts public GitHub repositories only")
        pull_request = repo["pullRequest"]
        projection = {field: pull_request[field] for field in fields}
    except (KeyError, TypeError) as error:
        raise ValueError("GitHub GraphQL response is missing requested PR data") from error

    if "state" in projection:
        # REST represents merged PRs as closed, with a separate merged flag.
        state = projection["state"]
        if state not in ("OPEN", "CLOSED", "MERGED"):
            raise ValueError("GitHub returned an unrecognized pull request state")
        projection["state"] = "open" if state == "OPEN" else "closed"
    return projection, byte_count


def fetch_pull_request(
    repository: str, number: int, fields: list[str] | None
) -> tuple[dict[str, Any], int]:
    """Return a full REST response or a GraphQL projection and its gh output size."""
    if not _REPOSITORY.fullmatch(repository) or repository.rsplit("/", 1)[1] in (".", ".."):
        raise ValueError("Repository must have the GitHub owner/name format")
    if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= 2**31 - 1:
        raise ValueError("Pull request number must be a positive GraphQL integer")
    if fields is not None:
        if not fields or not set(fields) <= SUPPORTED_FIELDS or len(set(fields)) != len(fields):
            raise ValueError("Projection fields must be unique members of number, title, state, draft")
        owner, repo = repository.split("/")
        return _fetch_projection(owner, repo, number, fields)

    payload, byte_count = _gh_api(["--method", "GET", f"repos/{repository}/pulls/{number}"])
    try:
        repo = payload["base"]["repo"]
        is_public = repo["private"] is False and repo.get("visibility", "public") == "public"
    except (KeyError, TypeError) as error:
        raise ValueError("GitHub REST response is missing the base repository") from error
    if not is_public:
        raise ValueError("The benchmark accepts public GitHub repositories only")
    return payload, byte_count
