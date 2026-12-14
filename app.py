import streamlit as st

from reviewer import (
    PROVIDERS,
    configured_api_key,
    review_with_ai,
    run_static_checks,
)


st.set_page_config(
    page_title="PyReview AI",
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
    '<div class="eyebrow">PYTHON QUALITY WORKSPACE</div>',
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
    provider = st.selectbox("AI provider", list(PROVIDERS))
    default_model = PROVIDERS[provider]["default_model"]
    model = st.text_input("Model", value=default_model)
    api_key = st.text_input(
        "API key",
        value=configured_api_key(provider),
        type="password",
        help=(
            "Used only for the AI review request. "
            "Environment variables are also supported."
        ),
    )
    st.caption(
        "Local checks run on this machine. AI review sends the code "
        "to your selected provider."
    )
    st.divider()
    st.markdown("**Checks included**")
    st.markdown(
        "- Python syntax\n- Flake8\n"
        "- Pylint\n- AI findings (optional)"
    )

left, right = st.columns([1.5, 1], gap="large")
with left:
    st.subheader("Your Python code")
    source = st.text_area(
        "Paste code to review",
        height=390,
        placeholder="def calculate_total(items):\n    return sum(items)\n",
        label_visibility="collapsed",
    )
    run_review = st.button(
        "Review code",
        type="primary",
        use_container_width=True,
    )
with right:
    st.subheader("Before you review")
    st.markdown(
        """
        - Paste a Python snippet or module.
        - Local static checks run without an API key.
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
        st.warning("Paste some Python code to start a review.")
    else:
        with st.spinner("Running local checks..."):
            static_results = run_static_checks(source)
        st.divider()
        st.subheader("Static analysis")

        syntax_error = static_results["syntax_error"]
        if syntax_error:
            st.error(
                f"Syntax error on line {syntax_error['line']}: "
                f"{syntax_error['message']}"
            )
        else:
            st.success("Python syntax is valid.")

        for tool in ("flake8", "pylint"):
            result = static_results[tool]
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

        if api_key.strip():
            with st.spinner(f"Reviewing with {provider}..."):
                try:
                    ai_result = review_with_ai(
                        source,
                        provider,
                        api_key,
                        model,
                    )
                except (RuntimeError, ValueError) as exc:
                    st.error(str(exc))
                else:
                    st.divider()
                    st.subheader("AI review")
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
                                st.caption(
                                    f"Suggestion: {finding['suggestion']}"
                                )
        else:
            st.caption(
                "AI review skipped. Add an API key in the sidebar "
                "to enable it."
            )
