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
- Saves code reviews to SQLite and provides history, review details, and analytics.
- Includes an About page describing the project, workflow, technology, and safety model.

## Run locally

Python 3.10 or newer is required. Clone the repository, create and activate a
virtual environment, install the dependencies, and start Streamlit:

```powershell
git clone https://github.com/jyothika939/jyo.git
cd jyo
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

On macOS or Linux, use the platform's Python 3 command and activation script:

```sh
git clone https://github.com/jyothika939/jyo.git
cd jyo
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

If `python3` is not available on your system, use `python` only if it points
to Python 3.10 or newer.

Paste code in the app, choose Flake8, Pylint, and/or AI review, then click
**Review code**. Syntax checking always runs. AI review requires you to enter your
own provider API key in the sidebar; the app does not read or prefill server
environment keys. It does not save keys in project files. Code is sent to the
selected provider only when AI review is enabled and submitted.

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

## Project report

See the [project report](PyReview_AI_Project_Report.pdf) and its
[editable HTML source](PyReview_AI_Project_Report.html).

## Deploy to Streamlit Community Cloud

1. Push this repository to GitHub.
2. Sign in at [Streamlit Community Cloud](https://share.streamlit.io/).
3. Choose **Create app**, select `jyothika939/jyo`, the `main` branch, and
   `app.py` as the entry point.
4. Deploy the app. No provider API key is required to start; users enter their
   own key in the app when requesting AI feedback.

The app stores review history in a local SQLite file. Community Cloud's local
filesystem is not durable storage, so history may be lost after a restart or
redeployment. Use a persistent external database for long-term cloud history.
