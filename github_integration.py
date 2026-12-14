import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen


_OWNER_PATTERN = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$"
)
_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024
_FILES_PER_PAGE = 100
_MAX_FILE_PAGES = 10


def parse_pull_request_reference(reference: str) -> tuple[str, str, int]:
    """Parse a GitHub pull-request URL or owner/repository#number reference."""
    value = reference.strip()
    parsed = urlparse(value)

    if parsed.scheme or parsed.netloc:
        if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
            raise ValueError(
                "Enter a pull request URL from https://github.com."
            )
        parts = parsed.path.strip("/").split("/")
        if (
            len(parts) not in {4, 5}
            or parts[2] != "pull"
            or (len(parts) == 5 and parts[4] != "files")
        ):
            raise ValueError(
                "Enter a pull request URL like "
                "https://github.com/owner/repository/pull/123 "
                "without extra path segments."
            )
        owner, repository, _, number = parts[:4]
    else:
        match = re.fullmatch(
            r"([^/\s]+)/([^#\s]+)#([0-9]+)",
            value,
        )
        if match is None:
            raise ValueError(
                "Enter a pull request URL or owner/repository#number."
            )
        owner, repository, number = match.groups()

    if not _OWNER_PATTERN.fullmatch(owner):
        raise ValueError("The GitHub repository owner is invalid.")
    if repository in {".", ".."} or not _REPOSITORY_PATTERN.fullmatch(
        repository
    ):
        raise ValueError("The GitHub repository name is invalid.")
    try:
        pull_number = int(number)
    except ValueError as exc:
        raise ValueError(
            "The pull request number must be a positive integer."
        ) from exc
    if pull_number < 1:
        raise ValueError("The pull request number must be a positive integer.")

    return owner, repository, pull_number


def _github_get_json(url: str, token: str) -> tuple[Any, int | None]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "PyReview-AI",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token.strip():
        headers["Authorization"] = f"Bearer {token.strip()}"

    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            remaining_header = response.headers.get("X-RateLimit-Remaining")
            try:
                remaining = (
                    int(remaining_header)
                    if remaining_header is not None
                    else None
                )
            except ValueError:
                remaining = None
            body = response.read(_MAX_RESPONSE_BYTES + 1)
            if len(body) > _MAX_RESPONSE_BYTES:
                raise RuntimeError(
                    "GitHub returned an unusually large response. "
                    "Try a smaller pull request."
                )
            try:
                return json.loads(body.decode("utf-8")), remaining
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise RuntimeError(
                    "GitHub returned an invalid API response."
                ) from exc
    except HTTPError as exc:
        if (
            exc.code == 403
            and exc.headers.get("X-RateLimit-Remaining") == "0"
        ):
            raise RuntimeError(
                "GitHub API rate limit reached. Add a token and try again."
            ) from exc
        if exc.code == 404:
            raise RuntimeError(
                "Pull request not found or inaccessible. For a private "
                "repository, use a token with pull-request read access."
            ) from exc
        if exc.code in {401, 403}:
            raise RuntimeError(
                "GitHub rejected the request. Check the token and its "
                "pull-request read permission."
            ) from exc
        raise RuntimeError(f"GitHub API returned HTTP {exc.code}.") from exc
    except URLError as exc:
        raise RuntimeError(
            f"Could not connect to GitHub: {exc.reason}"
        ) from exc
    except TimeoutError as exc:
        raise RuntimeError("The GitHub request timed out.") from exc


def fetch_pull_request(reference: str, token: str = "") -> dict[str, Any]:
    """Fetch pull-request metadata and changed-file patches from GitHub."""
    owner, repository, number = parse_pull_request_reference(reference)
    repository_path = f"https://api.github.com/repos/{owner}/{repository}"
    pull_request, rate_limit_remaining = _github_get_json(
        f"{repository_path}/pulls/{number}",
        token,
    )
    if not isinstance(pull_request, dict):
        raise RuntimeError("GitHub returned unexpected pull-request data.")

    files: list[dict[str, Any]] = []
    for page in range(1, _MAX_FILE_PAGES + 1):
        query = urlencode({"per_page": _FILES_PER_PAGE, "page": page})
        page_files, page_rate_limit_remaining = _github_get_json(
            f"{repository_path}/pulls/{number}/files?{query}",
            token,
        )
        if page_rate_limit_remaining is not None:
            rate_limit_remaining = (
                page_rate_limit_remaining
                if rate_limit_remaining is None
                else min(rate_limit_remaining, page_rate_limit_remaining)
            )
        if not isinstance(page_files, list):
            raise RuntimeError(
                "GitHub returned unexpected pull-request files."
            )
        for item in page_files:
            if not isinstance(item, dict) or not isinstance(
                item.get("filename"), str
            ):
                raise RuntimeError(
                    "GitHub returned an invalid changed-file entry."
                )
            files.append(
                {
                    "filename": item["filename"],
                    "status": str(item.get("status", "changed")),
                    "additions": item.get("additions", 0),
                    "deletions": item.get("deletions", 0),
                    "patch": item.get("patch"),
                }
            )
        if len(page_files) < _FILES_PER_PAGE:
            break
    else:
        raise RuntimeError(
            "This pull request changes more than 1,000 files, which is "
            "too many to load in one review."
        )

    return {
        "title": str(pull_request.get("title", "Pull request")),
        "state": str(pull_request.get("state", "unknown")),
        "url": f"https://github.com/{owner}/{repository}/pull/{number}",
        "rate_limit_remaining": rate_limit_remaining,
        "files": files,
    }
