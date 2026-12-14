# PyReview AI

A Streamlit app for reviewing Python code with local static analysis and optional
AI feedback from OpenAI or Gemini.

## Features

- Validates Python syntax locally.
- Runs Flake8 and Pylint against pasted code.
- Optionally asks OpenAI or Gemini for actionable review findings.
- Shows finding severity, explanation, suggested change, and line number when available.

## Run locally

Python 3.10 or newer is recommended.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

Paste Python code in the app and click **Review code**. Static checks work without an
AI key. To enable AI feedback, choose a provider and enter its API key in the sidebar.
Alternatively, set `OPENAI_API_KEY` or `GEMINI_API_KEY` in the environment before
starting Streamlit; the app never stores the key in project files.

AI review sends the pasted source to the selected provider. Do not submit secrets or
code you are not permitted to share. Review AI suggestions before applying them.

## Tests

```powershell
python -m unittest discover -s tests -v
```
