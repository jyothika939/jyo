import hashlib
import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from database import (
    get_review,
    get_reviews,
    initialize_database,
    save_review,
)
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


def calculate_quality_score(
    static_results: dict[str, Any] | None,
    ai_findings: int,
) -> int:
    if static_results is None:
        score = 100 - min(ai_findings * 5, 40)
    else:
        errors, warnings = static_finding_counts(static_results)
        score = 100 - (errors * 10) - (warnings * 5) - min(ai_findings * 3, 30)
    return max(0, min(100, score))


def static_analysis_text(static_results: dict[str, Any] | None) -> str:
    if static_results is None:
        return "Built-in static checks are not available for this language."
    lines: list[str] = []
    syntax_error = static_results["syntax_error"]
    lines.append(
        "Python syntax is valid."
        if syntax_error is None
        else f"Syntax error on line {syntax_error['line']}: "
        f"{syntax_error['message']}"
    )
    for tool in ("flake8", "pylint"):
        result = static_results.get(tool)
        if result is not None:
            lines.extend(["", f"{tool.title()}:", str(result["output"])])
    return "\n".join(lines)


def count_source_symbols(source: str) -> tuple[int, int]:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return 0, 0
    functions = sum(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for node in ast.walk(tree)
    )
    classes = sum(
        isinstance(node, ast.ClassDef)
        for node in ast.walk(tree)
    )
    return int(functions), int(classes)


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


initialize_database()

st.set_page_config(
    page_title="AI code review assistant",
    page_icon="🧪",
    layout="wide",
)

with st.sidebar:
    st.header("Navigation")
    page = st.radio(
        "Open page",
        ("Review workspace", "About"),
        index=0,
        key="navigation_page",
    )

if page == "About":
    st.title("About PyReview AI")
    st.write(
        "PyReview AI is a source-code review assistant that combines "
        "local static analysis with optional AI-generated findings."
    )

    purpose_col, safety_col = st.columns(2)
    with purpose_col:
        with st.container(border=True):
            st.subheader("Project purpose")
            st.write(
                "Help developers identify syntax errors, lint issues, bugs, "
                "security risks, and maintainability concerns before code "
                "is merged or deployed."
            )
    with safety_col:
        with st.container(border=True):
            st.subheader("Safe by design")
            st.write(
                "Uploaded and pasted source code is analyzed without executing "
                "it. API keys remain in the browser session and are not saved "
                "to project files."
            )

    st.subheader("How it works")
    step_cols = st.columns(4)
    steps = (
        ("1", "Submit code", "Paste source or upload a supported file."),
        ("2", "Run checks", "Validate Python syntax and run Flake8/Pylint."),
        ("3", "Ask AI", "Optionally request findings from OpenAI or Gemini."),
        ("4", "Save results", "Store the review and quality score in SQLite."),
    )
    for column, (number, title, description) in zip(step_cols, steps):
        with column:
            with st.container(border=True, height="stretch"):
                st.metric(title, number)
                st.write(description)

    st.subheader("Technology")
    tech_cols = st.columns(4)
    technologies = (
        ("Python", "Application and analysis logic"),
        ("Streamlit", "Interactive web interface"),
        ("SQLite", "Local review history"),
        ("Flake8 & Pylint", "Python static checks"),
    )
    for column, (name, description) in zip(tech_cols, technologies):
        with column:
            with st.container(border=True):
                st.markdown(f"**{name}**")
                st.caption(description)

    st.subheader("Supported workflows")
    st.markdown(
        "- Paste or upload source code for direct review\n"
        "- Review public or private GitHub pull-request patches\n"
        "- Compare saved quality scores and issue counts\n"
        "- Export review reports as Markdown"
    )
    st.info(
        "AI suggestions are assistive and may be incomplete or incorrect. "
        "Always verify findings before changing production code.",
        title="Responsible use",
    )
    st.stop()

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

reviews = get_reviews()
if reviews:
    review_df = pd.DataFrame(
        reviews,
        columns=[
            "ID",
            "Filename",
            "Lines",
            "Functions",
            "Classes",
            "Issues",
            "Score",
            "Date",
        ],
    )
    dashboard_scores = review_df["Score"].astype(float)
    dashboard_issue_count = int(review_df["Issues"].sum())
    metric_columns = st.columns(4)
    metric_columns[0].metric(
        "Total reviews",
        len(review_df),
        border=True,
    )
    metric_columns[1].metric(
        "Average score",
        f"{dashboard_scores.mean():.1f}/100",
        border=True,
    )
    metric_columns[2].metric(
        "Issues found",
        dashboard_issue_count,
        border=True,
    )
    metric_columns[3].metric(
        "Functions analyzed",
        int(review_df["Functions"].sum()),
        border=True,
    )
else:
    st.caption("No saved reviews yet. Your first analysis will appear here.")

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
                    "language": language,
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
    uploaded_file = st.file_uploader(
        "Upload source file",
        type=[
            "py",
            "js",
            "ts",
            "java",
            "c",
            "cpp",
            "cs",
            "go",
            "rs",
            "rb",
            "php",
            "kt",
            "swift",
            "txt",
        ],
        help="The file is read locally and is never executed.",
    )
    source = st.text_area(
        "Paste code to review",
        height=390,
        max_chars=MAX_REVIEW_CHARS,
        placeholder="def calculate_total(items):\n    return sum(items)\n",
        label_visibility="collapsed",
    )
    if uploaded_file is not None:
        uploaded_source = uploaded_file.getvalue().decode(
            "utf-8",
            errors="replace",
        )
        if uploaded_source.strip():
            source = uploaded_source
            st.caption(f"Using uploaded file: {uploaded_file.name}")
    filename = (
        uploaded_file.name
        if uploaded_file is not None
        else "pasted_code.py"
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

        ai_findings = len(ai_result["findings"]) if ai_result else 0
        if static_results is None:
            static_errors, static_warnings = 0, 0
        else:
            static_errors, static_warnings = static_finding_counts(
                static_results
            )
        issue_count = static_errors + static_warnings + ai_findings
        function_count, class_count = (
            count_source_symbols(source)
            if review_language == "Python"
            else (0, 0)
        )
        quality_score = calculate_quality_score(
            static_results,
            ai_findings,
        )
        save_review(
            filename,
            source,
            len(source.splitlines()),
            function_count,
            class_count,
            issue_count,
            quality_score,
            static_analysis_text(static_results),
            json.dumps(ai_result, ensure_ascii=False)
            if ai_result is not None
            else ai_message or "AI review was not run.",
        )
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

st.divider()
st.subheader("Review history")
saved_reviews = get_reviews()
if not saved_reviews:
    st.info("No review history available.")
else:
    history_df = pd.DataFrame(
        saved_reviews,
        columns=[
            "ID",
            "Filename",
            "Lines",
            "Functions",
            "Classes",
            "Issues",
            "Score",
            "Date",
        ],
    )
    st.dataframe(
        history_df,
        hide_index=True,
        alt="Saved code review history",
        height=260,
    )
    with st.expander("View a saved review"):
        review_id = st.number_input(
            "Review ID",
            min_value=int(history_df["ID"].min()),
            max_value=int(history_df["ID"].max()),
            step=1,
        )
        saved_review = get_review(int(review_id))
        if saved_review:
            st.subheader(str(saved_review[1]))
            st.metric("Quality score", f"{saved_review[7]:.1f}/100")
            st.code(saved_review[2], language="python")
            st.subheader("Static analysis")
            st.text(saved_review[8] or "No static-analysis details.")
            st.subheader("AI review")
            try:
                saved_ai_review = json.loads(saved_review[9])
            except (json.JSONDecodeError, TypeError):
                st.write(saved_review[9])
            else:
                render_findings(saved_ai_review)

st.divider()
st.subheader("Analytics")
if not saved_reviews:
    st.info("Complete an analysis to generate analytics.")
else:
    analytics_df = pd.DataFrame(
        saved_reviews,
        columns=[
            "ID",
            "Filename",
            "Lines",
            "Functions",
            "Classes",
            "Issues",
            "Score",
            "Date",
        ],
    )
    analytics_df["Date"] = pd.to_datetime(
        analytics_df["Date"],
        utc=True,
        errors="coerce",
    )
    analytics_df = analytics_df.sort_values("Date")
    chart_col, issue_col = st.columns(2)
    with chart_col:
        st.markdown("**Quality score over time**")
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis"},
                "dataset": {"source": analytics_df[["Date", "Score"]]},
                "xAxis": {"type": "time"},
                "yAxis": {"type": "value", "min": 0, "max": 100},
                "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                "series": [{"type": "line", "showSymbol": True}],
            },
            alt="Saved review quality scores over time",
            height=320,
        )
    with issue_col:
        st.markdown("**Issues found per review**")
        issue_chart_df = analytics_df[["Filename", "Issues"]].copy()
        st.echarts_chart(
            {
                "tooltip": {"trigger": "axis"},
                "dataset": {"source": issue_chart_df},
                "xAxis": {"type": "category"},
                "yAxis": {"type": "value", "min": 0},
                "series": [{"type": "bar", "encode": {"x": "Filename", "y": "Issues"}}],
            },
            alt="Issue counts for saved code reviews",
            height=320,
        )
