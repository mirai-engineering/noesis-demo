# Noesis Demo — AI Lead Generator

**A real AI application to explore, experiment with, and optimize using Noesis.**

Want to try [Noesis](https://noesisapp.io) but don't have an AI application ready to integrate? We built this one for you.

This repository is a small desktop app that scores sales leads with two language-model calls. It includes 500 fictional contacts, so you can run it without bringing your own data.

The window below is that app. The sample file is loaded, and 10 of the 500 people have already been scored. The rubric says who should rank higher. **Score next 10** takes the next unscored leads and, for each one, makes two OpenRouter calls with the same model. The first call reads the company and the title. The second call waits for that analysis, then returns a score from 0 to 100 and a short reason. The name stays on your machine and is not part of either call.

![Lead generator with the rubric filled in and Score next 10.](demo-image.png)

Run a batch, read the scores, then use Noesis to test whether other model combinations can produce a comparable ranking at a lower cost.

## What the application does

You have a list of professional contacts and a description of the customer you want. Reading every row by hand does not scale.

Write that description in the rubric. The app scores each lead from 0 to 100 and gives a short reason. The highest score is listed first.

The rubric is already filled in:

> Score higher when the person currently buys, builds, or implements software. A matching title alone is not enough; the company should be a plausible customer.

You can replace it. Two other examples:

> Prioritize founders, CTOs, and engineering leaders at companies that build AI-powered software.

> Look for people who buy, build, or implement software at healthcare companies.

The model sees a company and a title. Names stay on your machine and are joined to the score only for the list you see.

## How it works

Each lead is two calls. The second call waits for the first.

```mermaid
flowchart LR
    A["Company and title"] --> B["Call 1: Analyze"]
    B --> C["Analysis"]
    C --> E["Call 2: Evaluate"]
    D["Your rubric"] --> E
    E --> F["Score and reason"]
```

**Analyze.** The first call reads the company and the title. It returns a structured analysis: current role, earlier roles, skills, education, and evidence. It does not score, and it is told not to use outside knowledge.

**Evaluate.** The second call reads that analysis plus your rubric. It returns an integer score from 0 to 100 and one short reason.

Both calls use the same OpenRouter model. A batch is up to 10 leads, so a full batch is 20 calls. The window stays on “Scoring batch…” until those calls finish. A failed batch is not saved.

### Why this is a useful Noesis workload

The two calls do different jobs. One turns a company and a title into an analysis. The other judges that analysis against a rubric.

A smaller model might be enough for one of those jobs. Changing both models changes the ranking you see, which is the result that matters.

With four models to choose from, two steps already have 16 combinations. Ten steps, with the same four models at each step, pass one million. Noesis runs those comparisons against this app’s scores and reasons, instead of asking you to swap the model by hand and rescore.

## Getting started

You need:

- [Node.js 24 LTS](https://nodejs.org/)
- [Python 3](https://www.python.org/downloads/) available as `python3`
- An [OpenRouter API key](https://openrouter.ai/keys)
- Git, if you clone rather than download a ZIP

You do not need a GPU, a local model, or your own contacts.

### 1. Get the code

```bash
git clone https://github.com/mirai-engineering/noesis-demo.git
cd noesis-demo
```

Or download the repository as a ZIP from GitHub and open the extracted folder.

### 2. Configure OpenRouter

```bash
cp .env.example .env
```

`.env.example` already sets the baseline model:

```env
OR_API_KEY=
OR_MODEL=openai/gpt-4.1
```

Put your OpenRouter key in `OR_API_KEY`. Leave `openai/gpt-4.1` in place for the first run so later comparisons start from the same model. Another OpenRouter model is fine if it returns a JSON object.

Do not commit `.env`.

### 3. Install and launch

```bash
npm ci
npm start
```

The window opens on its own. The first launch imports `sample-leads.csv`: 500 fictional people.

## Try it

1. Read the rubric, or replace it. Keep it under 2,000 characters, with no email addresses or links.
2. Click **Score next 10**.
3. Wait until “Scoring batch…” clears.
4. Read the ranked leads. Each row is a score, a name, a title, a company, and a reason.

Click again for the next ten unscored leads. Scores are stored in a local database, so closing the window does not clear them.

Scoring uses your OpenRouter key and can cost money. A single batch is enough to continue into Noesis.

## Optimize it with Noesis

This repository does not include Noesis. You add it the same way you would add it to your own app.

A coding assistant such as Claude Code, Codex, Cursor, or Grok Build can do the integration with you. Keep the OpenRouter setup in place while you trace and compare. Serving through Noesis comes last, and only if you choose it.

### 1. Connect the app

Sign in at [noesisapp.io](https://noesisapp.io) and create an application. **Lead Generator** is a clear name.

Add the Noesis variables from the dashboard to `.env`. Open this repository in your coding assistant, copy **Prompt I** from the dashboard, and give that prompt to the assistant.

Review the changes it proposes before accepting them.

### 2. Record one batch

Restart the app:

```bash
npm start
```

In the Noesis dashboard, select **Start recording**. In Lead Generator, click **Score next 10** and let the batch finish. Back in the dashboard, select **Stop and save**.

That trace is one real run: the rubric, the company and title for each lead, both calls, and the scores and reasons. The app still calls OpenRouter.

### 3. Say what a good result is

Open the saved trace and check the input and the outcome.

For this app, a useful result means:

- Every lead has an integer score from 0 to 100.
- People who match the rubric score higher than people who do not.
- The reason cites the analysis, not a guess about facts the model never saw.

Correct the reference output if the run got one wrong, then save the evaluation settings. Noesis compares later runs with this outcome, not with a generic model benchmark.

### 4. Run the optimization

Ask the coding assistant to start the Noesis runner with the CLI, using the dashboard instructions. Leave that process running.

In the dashboard, select **Preview experiment**, read the scope and budget, and approve the experiment.

Noesis tries model combinations for the analyze step and the evaluate step, runs them, and scores them against the settings you saved. A larger search takes longer.

### 5. Read the results

Compare configurations by output quality, estimated cost, and the model assigned to each step.

One step may be fine on a smaller model while the other still needs the baseline model. The decision is whether the ranking and reasons still meet the bar you set.

### 6. Serve the models you picked

When you want the app to use a result, apply those model assignments in the dashboard.

Copy **Prompt II** and give it to the coding assistant so it connects Lead Generator to Noesis serving. Restart with `npm start` and score another batch.

You can also stop here and keep calling OpenRouter. Serving is optional.

## Make it your own

- Change the rubric.
- Set a different `OR_MODEL` and record a new baseline.
- Compare results on a later batch of leads.
- Edit the two prompts in `desktop/workflow.ts`.
- Add another model call to the workflow.

A longer chain is a larger search. The same recording and comparison steps still apply.

## Under the hood

Electron and React for the window, TypeScript for the workflow, SQLite for scores, and a Python script for the CSV import.

| File | Purpose |
| --- | --- |
| `desktop/workflow.ts` | Analyze, then evaluate |
| `desktop/openrouter.ts` | OpenRouter chat requests |
| `desktop/main.ts` | Window, import, and saved scores |
| `desktop/ui.tsx` | Rubric, batch button, and ranked list |
| `sample-leads.csv` | 500 fictional contacts |
| `import_csv.py` | Loads that CSV into the local database |
| `.env.example` | `OR_API_KEY` and `OR_MODEL` |

Company, title, rubric, and the analysis are sent to OpenRouter. Names are not.

### Tests

```bash
npm test
```

Tests use a fake model and a synthetic CSV. They do not call OpenRouter.

## Feedback

If something breaks, or a model combination surprises you, open an [issue](https://github.com/mirai-engineering/noesis-demo/issues) or write via [noesisapp.io](https://noesisapp.io).

**Built by Noesis.** Find the right models for a workflow without trying every combination yourself.

[Try Noesis](https://noesisapp.io)
