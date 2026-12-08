# Lead generator

Electron desktop app. The interface is React and TypeScript. SQLite stores scores. Python only reads `sample-leads.csv`. TypeScript makes the two OpenRouter calls.

With Node.js 24 LTS installed, run from this directory:

```sh
npm ci
npm start
```

`npm start` builds the app and opens Electron. Put `OR_API_KEY` and `OR_MODEL` in `.env` at the repo root before launching. Shell variables can override them. Never commit real API keys. `python3` must be on `PATH`; the importer uses the Python standard library.

On first launch the app imports `sample-leads.csv` into `leads.sqlite` in Electron’s user-data directory. The file has 500 fictional leads. Names stay in the local database. Company and title are what the model sees. URL and email text is stripped. Rows with neither a company nor a title are skipped.

Write a rubric and click **Score next 10** (or fewer when the queue is shorter). For each lead the app asks OpenRouter to analyze the company and title, then to score that analysis against the rubric from 0 to 100 and give a reason. The list shows the highest score first. Ties stay in file order. A failed request does not save a partial batch. Requests may incur charges.

## Validate offline

```sh
npm test
```

The TypeScript tests use a fake model. The Python tests use a synthetic CSV and SQLite. Neither test needs a key or makes a paid call.
