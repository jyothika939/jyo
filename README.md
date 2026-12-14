# PyReview AI

A Streamlit app for reviewing Python code with selectable local static analysis
and optional AI feedback from OpenAI or Gemini.

## Features

- Validates Python syntax locally.
- Runs Flake8 and Pylint against pasted code.
- Optionally asks OpenAI or Gemini for actionable review findings.
- Fetches GitHub pull-request diffs and reviews changed Python files.
- Summarizes findings and keeps review results visible when settings change.
- Provides a Markdown report that can be copied from its code block.
- Shows finding severity, explanation, suggested change, and line number when available.

## Run locally

Python 3.10 or newer is required.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

Paste Python code in the app, choose Flake8, Pylint, and/or AI review, then click
**Review code**. Syntax checking always runs. AI review requires you to enter your
own provider key in the sidebar; server environment keys are not prefilled or used.
The app does not save keys in project files. Code is sent to the selected provider
only when AI review is enabled and submitted.

Paste a GitHub pull request URL into **Review a GitHub pull request** to fetch and
display its changed files. Public pull requests do not need a GitHub token. For
private repositories, enter your own token with read-only pull-request access in
the sidebar. The app does not post comments or make changes on GitHub. If AI review
is enabled, changed Python patches are sent to the selected AI provider; other file
patches are only displayed. GitHub results are cached for five minutes.

In VS Code, open `app.py` and click **Run Python File**. It starts the Streamlit app
and opens it in your browser. The app's review results appear on the page.

AI review sends the pasted source to the selected provider. Do not submit secrets or
code you are not permitted to share. Review AI suggestions before applying them.

## Tests

```powershell
python -m unittest discover -s tests -v
```
