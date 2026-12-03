# Local LinkedIn prospect review

Approve a local import of your LinkedIn `Connections.csv`, enter a search term, and click **Evaluate first**. For each of the next 10 connections, the app makes two requests: summarize the profile, then score that summary against the search term. The score is `10×alignment + 6×evidence + 4×ability`, from 0 to 100. People are sorted by that score, highest first. Ties stay in export order. Mark them **Keep** or **Pass** in **Active review**. Scored people stay visible in **Evaluated picks**, with their decisions and the option to change them. Unreviewed people remain active when you evaluate another batch. These are local review decisions. There are no LinkedIn actions. Verify current roles and fit yourself.

A usable result advances past the whole batch. A failed request or local save does not advance the queue. Rows with neither a company nor a title are skipped locally. Re-import the same export after a restart to resume. The app saves row indices, the search term, the three marks, the score, a one-sentence reason, and decisions in `Connections.prospects.json` beside your CSV. Use one process per progress file, and keep it private. If the export changes, use a new `--state /path/to/progress.json` rather than reusing the old progress. An older progress file from the previous ranking format will not load.

## Launch

From the standalone test apps project root, create an environment just for LinkedIn. The setup may download packages from a trusted public index; use `--offline` on the install if those packages are already cached.

```sh
uv --no-config venv --python 3.12 linkedin-prospects/.venv
uv --no-config pip install --python linkedin-prospects/.venv/bin/python 'httpx==0.28.1' 'openai==1.109.1'
```

Launch without inference (supply your own CSV path):

```sh
linkedin-prospects/.venv/bin/python linkedin-prospects/app.py --csv /path/to/Connections.csv
```

For approved live evaluation only, set your customer-owned `OR_API_KEY` in the shell and add `--model` with the exact OpenRouter model you approve. The app never reads an env file.

Open **http://127.0.0.1:8766/**. Use `--port` to choose an unused port and `--csv /path/to/Connections.csv` to override the default LinkedIn export under `~/Downloads/Basic_LinkedInDataExport_10-15-2026/` (with a `.zip` folder fallback). Omit `--model` to import and review without inference. The app binds only to IPv4 loopback, has no login, and is for one trusted local user, not sharing or deployment.

## What leaves the computer

**Evaluate first** and **Evaluate next** authorize OpenRouter and its serving provider to receive, for each person, the professional profile and then the search term plus that summary. A connection row supplies company and title. Headline, about, role history, education, skills, and certifications from the same export folder are included only for the account owner when that person's name matches a connection. The customer-owned OpenRouter account may be charged even if the batch fails. There are no automatic retries or fallback. The selected route needs non-streaming Chat Completions with JSON-object responses and a token limit. No live pricing or route was verified.

The app never sends names, email or profile URL fields from the export. Don't put them or other sensitive information in the search term; the app rejects recognizable emails and links, but it is not a general personal-data detector. A company and title can still identify a person. Local import and review send nothing to third parties.

## Validate offline

From the standalone project root, using the environment created above:

```sh
linkedin-prospects/.venv/bin/python -m unittest discover -s linkedin-prospects -v
```

Tests use synthetic CSVs, a loopback UI and mock HTTP. They do not require keys or make paid inference calls.
