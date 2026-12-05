# LinkedIn Prospects

Electron desktop app. The interface is React and TypeScript. SQLite stores the import. Python only reads the LinkedIn CSV. TypeScript makes the two OpenRouter calls.

With Node.js 24 LTS installed, run from this directory:

```sh
npm ci
npm start
```

`npm start` builds the app and opens Electron. Put `OR_API_KEY` and `OR_MODEL` in `.env` at the repo root before launching. Shell variables can override them. Never commit real API keys. `python3` must be on `PATH`; the importer uses the Python standard library.

Choose a LinkedIn `Connections.csv`. The app runs `import_csv.py`, which writes names, companies, and titles into `prospects.sqlite` in Electron’s user-data directory. URL and email columns are not stored. Rows with neither a company nor a title are skipped. Importing again replaces the current dataset after confirmation. A failed import leaves the previous dataset in place.

Enter a search term and click **Analyze next 10** (or fewer when the queue is shorter). For each person the app asks OpenRouter to summarize the company and title, then to mark alignment, evidence, and ability from 0 to 5. The app computes `10×alignment + 6×evidence + 4×ability` and lists the highest score first. Ties stay in export order. A failed request does not save a partial batch. Names, emails, and profile URLs are not sent. Company and title can still identify a person. Requests may incur charges. There is no LinkedIn browser access or messaging.

## Validate offline

```sh
npm test
```

The TypeScript tests use a fake model. The Python tests use a synthetic CSV and SQLite. Neither test needs a key or makes a paid call.
