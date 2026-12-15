import hashlib
import subprocess
import sys
from pathlib import Path
from typing import Any

import streamlit as st

from github_integration import fetch_pull_request
from reviewer import (
    LANGUAGES,
    PROVIDERS,
    detect_language,
    review_with_ai,
    run_static_checks,
    selected_static_checks,
    static_finding_counts,
)

MAX_REVIEW_CHARS = 100_000

@st.cache_data(show_spinner=False)
def cached_static_checks(
    source: str,
    checks: tuple[str, ...],
) -> dict[str, Any]:
    return run_static_checks(source, checks=checks)


@st.cache_data(ttl=300, show_spinner=False)
def cached_pull_request(
    reference: str,
    token_hash: str,
    _token: str,
) -> dict[str, Any]:
    return fetch_pull_request(reference, _token)


def render_findings(ai_result: dict[str, Any] | None) -> None:
    if not ai_result:
        return
    if ai_result["summary"]:
        st.write(ai_result["summary"])
    if not ai_result["findings"]:
        st.success("No actionable findings returned.")
    for finding in ai_result["findings"]:
        line_text = (
            f" · line {finding['line']}"
            if finding["line"]
            else ""
        )
        with st.container(border=True):
            st.markdown(
                f"**{finding['severity']} · "
                f"{finding['title']}**{line_text}"
            )
            if finding["explanation"]:
                st.write(finding["explanation"])
            if finding["suggestion"]:
                st.caption(f"Suggestion: {finding['suggestion']}")


def review_markdown(
    title: str,
    static_results: dict[str, Any] | None,
    ai_result: dict[str, Any] | None,
    *,
    pull_request_url: str | None = None,
    changed_file_count: int | None = None,
) -> str:
    lines = [f"# {title}", ""]
    if pull_request_url:
        lines.extend([f"Pull request: {pull_request_url}", ""])
    if changed_file_count is not None:
        lines.append(f"Changed files: {changed_file_count}")

    if static_results is not None:
        errors, warnings = static_finding_counts(static_results)
        lines.extend(
            [
                f"Static analysis: {errors} errors, {warnings} warnings",
                "",
                "## Static analysis details",
            ]
        )
        syntax_error = static_results["syntax_error"]
        if syntax_error:
            line = syntax_error["line"]
            location = f" on line {line}" if line else ""
            lines.append(
                f"- Syntax error{location}: {syntax_error['message']}"
            )
        else:
            lines.append("- Python syntax is valid.")
        for tool in ("flake8", "pylint"):
            result = static_results.get(tool)
            if result is not None:
                lines.extend(
                    [
                        "",
                        f"### {tool.title()}",
                        str(result["output"]),
                    ]
                )

    if ai_result is not None:
        lines.extend(
            [
                "",
                f"AI findings: {len(ai_result['findings'])}",
                "",
                "## AI review",
            ]
        )
        if ai_result["summary"]:
            lines.extend(["", ai_result["summary"]])
        for finding in ai_result["findings"]:
            location = (
                f" (line {finding['line']})"
                if finding["line"]
                else ""
            )
            lines.extend(
                [
                    "",
                    f"### {finding['severity']}: "
                    f"{finding['title']}{location}",
                ]
            )
            if finding["explanation"]:
                lines.extend(["", finding["explanation"]])
            if finding["suggestion"]:
                lines.extend(["", f"Suggestion: {finding['suggestion']}"])
    return "\n".join(lines)


def render_markdown_copy(markdown: str) -> None:
    with st.expander("Copy review as Markdown"):
        st.caption("Use the copy icon on the Markdown block.")
        st.code(markdown, language="markdown")


if __name__ == "__main__" and not st.runtime.exists():
    raise SystemExit(
        subprocess.call(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(Path(__file__).resolve()),
                *sys.argv[1:],
            ]
        )
    )


st.set_page_config(
    page_title="AI code review assistant",
    page_icon="🧪",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container { max-width: 1180px; padding-top: 2rem; }
    .eyebrow { color: #e2b63f; font-size: .78rem; font-weight: 700;
               letter-spacing: .16em; text-transform: uppercase; }
    .hero { border: 1px solid #303541; border-radius: 18px; padding: 1.6rem;
            background: linear-gradient(135deg, #171a20, #101216); }
    .muted { color: #a7adba; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="eyebrow">MULTI-LANGUAGE QUALITY WORKSPACE</div>',
    unsafe_allow_html=True,
)
st.title("AI Code Review Assistant")
st.markdown(
    '<div class="hero"><h3>Catch issues before they reach production.</h3>'
    '<p class="muted">Run local lint checks, then ask an AI reviewer for '
    "actionable feedback on bugs, reliability, security, and code quality."
    "</p></div>",
    unsafe_allow_html=True,
)
st.write("")

with st.sidebar:
    st.header("Review settings")
    language = st.selectbox("Programming language", LANGUAGES)
    provider = st.selectbox("AI provider", list(PROVIDERS))
    model = st.selectbox("Model", PROVIDERS[provider]["models"])
    api_key = st.text_input(
        "API key",
        type="password",
        help="Enter your own key. It is not saved in project files.",
    )
    github_token = st.text_input(
        "GitHub token (optional)",
        type="password",
        help=(
            "Needed for private repositories or higher API limits. "
            "Enter your own token with read-only pull-request access."
        ),
    )
    st.markdown("**Checks to run**")
    python_checks_enabled = language == "Python"
    run_flake8 = st.checkbox(
        "Flake8",
        value=True,
        disabled=not python_checks_enabled,
    )
    run_pylint = st.checkbox(
        "Pylint",
        value=True,
        disabled=not python_checks_enabled,
    )
    include_ai_review = st.checkbox("AI review", value=True)
    st.caption(
        "AI review sends code or pull-request patches to the selected "
        "provider after you submit a review."
    )

st.divider()
st.subheader("Review a GitHub pull request")
st.caption(
    "Public pull requests work without a token. For private repositories, "
    "provide a token with read-only pull-request access."
)
with st.form("github_pr_review"):
    pull_request_reference = st.text_input(
        "GitHub pull request",
        placeholder="https://github.com/owner/repository/pull/123",
    )
    review_pull_request = st.form_submit_button(
        "Fetch pull request",
        type="primary",
    )

if review_pull_request:
    st.session_state["pr_review_result"] = None
    if not pull_request_reference.strip():
        st.warning("Enter a GitHub pull request URL to continue.")
    else:
        with st.spinner("Fetching pull request from GitHub..."):
            try:
                token_hash = hashlib.sha256(
                    github_token.encode("utf-8")
                ).hexdigest()
                pull_request = cached_pull_request(
                    pull_request_reference,
                    token_hash,
                    github_token,
                )
            except (RuntimeError, ValueError) as exc:
                st.error(str(exc))
            else:
                reviewable_files = [
                    item for item in pull_request["files"] if item["patch"]
                ]
                changed_file_count = len(pull_request["files"])
                ai_result = None
                ai_error = None
                ai_message = None
                if include_ai_review and reviewable_files:
                    pr_diff = "\n\n".join(
                        f"diff -- {item['filename']}\n{item['patch']}"
                        for item in reviewable_files
                    )
                    if len(pr_diff) > MAX_REVIEW_CHARS:
                        ai_message = (
                            "The code changes are too large for one AI "
                            "request. Review the patches above or use the "
                            "paste-code review for smaller sections."
                        )
                    elif not api_key.strip():
                        ai_message = (
                            "Enter your AI provider key in the sidebar to "
                            "review the code changes."
                        )
                    else:
                        with st.spinner(f"Reviewing with {provider}..."):
                            try:
                                ai_result = review_with_ai(
                                    pr_diff,
                                    provider,
                                    api_key,
                                    model,
                                    is_diff=True,
                                    language=language,
                                )
                            except (RuntimeError, ValueError) as exc:
                                ai_error = str(exc)
                elif not include_ai_review:
                    ai_message = "AI review is disabled in the sidebar."
                elif not reviewable_files:
                    ai_message = (
                        "GitHub did not provide patches for the changed "
                        "files, so they cannot be reviewed here."
                    )
                st.session_state["pr_review_result"] = {
                    "pull_request": pull_request,
                    "ai_result": ai_result,
                    "ai_error": ai_error,
                    "ai_message": ai_message,
                    "changed_file_count": changed_file_count,
                    "language": review_language,
                }

if st.session_state.get("pr_review_result"):
    pr_result = st.session_state["pr_review_result"]
    pull_request = pr_result["pull_request"]
    st.subheader(pull_request["title"])
    st.caption(
        f"{pull_request['state'].title()} · "
        f"{len(pull_request['files'])} changed files"
    )
    if pull_request["rate_limit_remaining"] is not None:
        st.caption(
            "GitHub API requests remaining at fetch: "
            f"{pull_request['rate_limit_remaining']}"
        )
    st.link_button("Open pull request on GitHub", pull_request["url"])
    for item in pull_request["files"]:
        with st.expander(
            f"{item['filename']} "
            f"(+{item['additions']} / -{item['deletions']})"
        ):
            if item["patch"]:
                st.code(item["patch"], language="diff")
            else:
                st.caption(
                    "GitHub did not provide a text patch for this file."
                )
    if pr_result["ai_message"]:
        st.info(pr_result["ai_message"])
    if pr_result["ai_error"]:
        st.error(pr_result["ai_error"])
    if pr_result["ai_result"] is not None:
        ai_result = pr_result["ai_result"]
        st.subheader("Pull-request AI review")
        st.info(f"AI findings: {len(ai_result['findings'])}")
        render_findings(ai_result)
    pr_markdown = review_markdown(
        pull_request["title"],
        None,
        pr_result["ai_result"],
        pull_request_url=pull_request["url"],
        changed_file_count=len(pull_request["files"]),
    )
    render_markdown_copy(pr_markdown)

st.divider()
left, right = st.columns([1.5, 1], gap="large")
with left:
    st.subheader("Your code")
    source = st.text_area(
        "Paste code to review",
        height=390,
        max_chars=MAX_REVIEW_CHARS,
        placeholder="def calculate_total(items):\n    return sum(items)\n",
        label_visibility="collapsed",
    )
    run_review = st.button(
        "Review code",
        type="primary",
        width="stretch",
    )
with right:
    st.subheader("Before you review")
    st.markdown(
        """
        - Paste a snippet or module in the selected language.
        - Python static checks run locally without an API key.
        - Add a provider key to include AI feedback.
        - Avoid pasting secrets or sensitive source code.
        """
    )
    st.info(
        "AI findings are suggestions. Verify them before changing "
        "production code."
    )

if run_review:
    if not source.strip():
        st.warning("Paste some code to start a review.")
    elif len(source) > MAX_REVIEW_CHARS:
        st.error(
            f"Code must be {MAX_REVIEW_CHARS:,} characters or fewer."
        )
    else:
        review_language = (
            detect_language(source)
            if language == "Auto-detect"
            else language
        )
        if review_language == "Python":
            selected_checks = tuple(
                check
                for check, selected in (
                    ("flake8", run_flake8),
                    ("pylint", run_pylint),
                )
                if selected
            )
            with st.spinner("Running Python checks..."):
                static_results = cached_static_checks(source, selected_checks)
        else:
            selected_checks = ()
            static_results = None
        ai_result = None
        ai_error = None
        ai_message = None
        if include_ai_review and not api_key.strip():
            ai_message = (
                "Enter your AI provider key in the sidebar to run AI review."
            )
        elif include_ai_review:
            with st.spinner(f"Reviewing with {provider}..."):
                try:
                    ai_result = review_with_ai(
                        source,
                        provider,
                        api_key,
                        model,
                        language=review_language,
                    )
                except (RuntimeError, ValueError) as exc:
                    ai_error = str(exc)
        else:
            ai_message = "AI review is disabled in the sidebar."

        st.session_state["code_review_result"] = {
            "static_results": static_results,
            "ai_result": ai_result,
            "ai_error": ai_error,
            "ai_message": ai_message,
            "checks": selected_checks,
            "language": language,
        }

if st.session_state.get("code_review_result"):
    code_result = st.session_state["code_review_result"]
    reviewed_language = code_result["language"]
    static_results = code_result["static_results"]
    ai_result = code_result["ai_result"]
    if static_results is None:
        errors, warnings = 0, 0
    else:
        errors, warnings = static_finding_counts(static_results)
    ai_findings = len(ai_result["findings"]) if ai_result else 0
    st.divider()
    st.subheader("Review summary")
    st.info(
        f"{errors} static errors · {warnings} static warnings · "
        f"{ai_findings} AI findings"
    )
    if static_results is not None:
        st.subheader("Static analysis")
        syntax_error = static_results["syntax_error"]
        if syntax_error:
            line = syntax_error["line"]
            location = f" on line {line}" if line else ""
            st.error(
                f"Syntax error{location}: {syntax_error['message']}"
            )
        else:
            st.success("Python syntax is valid.")
        for tool in ("flake8", "pylint"):
            result = static_results[tool]
            if result is None:
                continue
            with st.expander(tool.title(), expanded=True):
                if result["available"]:
                    if result["exit_code"] == 0:
                        st.success(result["output"])
                    else:
                        st.code(result["output"], language="text")
                else:
                    st.warning(
                        f"{result['output']} "
                        "Install dependencies from requirements.txt."
                    )
    else:
        st.info(
            "Built-in static checks are currently available for Python only; "
            "AI review can analyze the selected language."
        )
    if code_result["ai_message"]:
        st.info(code_result["ai_message"])
    if code_result["ai_error"]:
        st.error(code_result["ai_error"])
    if ai_result is not None:
        st.subheader("AI review")
        render_findings(ai_result)
    report = review_markdown(
        f"{reviewed_language} code review",
        static_results,
        ai_result,
    )
    render_markdown_copy(report)
