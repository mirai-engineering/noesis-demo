# Lead generator

A desktop demo. You write a rubric, and the app scores 500 fictional leads against it. Each lead takes two model calls. The second call waits until the first one has returned an analysis.

![Ten scored leads, highest score first.](demo-image.png)

This is one finished batch. Ten of the 500 fictional leads are scored. The highest score is first. Each row shows the score, the person, the title and company, and the reason. Names appear only in this window.

A production lead generator might chain about fifteen dependent calls and try many models. This demo has two calls and one model. Trying a different model means changing the app.

```mermaid
flowchart TD
  rubric[Rubric typed in the app]
  lead[Company and title for one lead]
  analyze[Call 1: analyze those facts]
  analysis[Analysis]
  evaluate[Call 2: judge that analysis against the rubric]
  saved[Score from 0 to 100, and a reason]
  rubric --> evaluate
  lead --> analyze --> analysis --> evaluate --> saved
```

The picture above is this demo. The picture below is the pain it stands in for. Fifteen calls in a line, and a new model has to be tried at every step. Nothing in this repo draws or runs that chain.

```mermaid
flowchart LR
  models[Many models to try]
  models -.-> c1
  models -.-> c2
  models -.-> c15
  c1[Call 1] --> c2[Call 2] --> c3[Call 3] --> more["…"] --> c15[Call 15]
```

Call 1 reads the company and the title. Call 2 reads that analysis plus your rubric and returns the score and the reason. Names never leave the machine.

## Score a batch

You need Node.js 24 LTS, `python3` on your `PATH`, and an OpenRouter key.

From this directory:

```sh
npm ci
npm start
```

Before the window opens, put `OR_API_KEY` and `OR_MODEL` in `.env` at the repo root. Do not commit that file.

On first launch the app loads `sample-leads.csv`: 500 fictional people. The model sees a company and a title. Names stay local.

The rubric is already filled in. Change it if you want, then click **Score next 10**. The app analyzes a lead, scores that analysis, and moves to the next lead. It does this for up to ten leads. The window stays on “Scoring batch…” until all of those calls finish. The highest score is listed first. A failed batch is not saved. Requests may cost money.

Click again to score the next ten. Five hundred leads is fifty clicks.

## Check it without a key

```sh
npm test
```

The tests use a fake model and a synthetic CSV. They do not call OpenRouter.
