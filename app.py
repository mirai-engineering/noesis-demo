"""Single-user, loopback-only LinkedIn prospect review; no sending."""

import argparse
import asyncio
import base64
import csv
import hashlib
import json
import os
import secrets
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs

from openai import OpenAIError

from prospects import BATCH_SIZE, DEFAULT_CSV, openrouter_client, prepare_input, score_prospects, score_total, read_connections

DECISIONS = {"keep": "Kept", "pass": "Passed", "pending": "Not reviewed"}


def text(value):
    return escape(str(value), quote=True)


def role_and_company(row):
    return f"{text(row['position'] or '(no title)')} at {text(row['company'] or '(no company)')}"


def csp_hash(source):
    return "'sha256-" + base64.b64encode(hashlib.sha256(source.encode()).digest()).decode() + "'"


def load_progress(path, connections):
    export = hashlib.sha256(json.dumps(connections, ensure_ascii=True).encode()).hexdigest()
    try:
        progress = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"export": export, "batches": []}
    if progress["export"] != export:
        raise ValueError("Saved progress belongs to a different export.")
    batches = progress["batches"]
    if not isinstance(batches, list):
        raise ValueError("Invalid saved batches.")
    for i, batch in enumerate(batches):
        start = i * BATCH_SIZE
        end = min(start + BATCH_SIZE, len(connections))
        picks = batch["picks"]
        expected = list(range(start, end))
        if (start >= end or batch["end"] != end or not isinstance(batch["thesis"], str)
                or len(picks) != end - start
                or any(type(pick["row"]) is not int or pick["decision"] not in DECISIONS
                       or type(pick["alignment"]) is not int or type(pick["evidence"]) is not int
                       or type(pick["ability"]) is not int or not isinstance(pick["because"], str)
                       or not 0 <= pick["alignment"] <= 5 or not 0 <= pick["evidence"] <= 5
                       or not 0 <= pick["ability"] <= 5 or not 1 <= len(pick["because"]) <= 400
                       or pick["score"] != score_total(pick["alignment"], pick["evidence"], pick["ability"])
                       for pick in picks)
                or sorted(pick["row"] for pick in picks) != expected):
            raise ValueError("Invalid saved batch.")
    return progress


def save_progress(path, progress):
    # Replace only after a complete write, so unsuccessful batches leave the prior state intact.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(progress, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


async def infer(payload, *, model):
    key = os.environ.get("OR_API_KEY")
    if not key:
        raise ValueError("Export OR_API_KEY in your shell before launch; no .env file is loaded by the app.")
    async with openrouter_client(key) as client:
        return await score_prospects(payload, client=client, model=model, openrouter=True)


def make_server(*, port, path, model=None, state_path=None):
    state_path = state_path if state_path is not None else path.with_suffix(".prospects.json")
    if state_path.resolve() == path.resolve():
        raise ValueError("The progress file cannot be the CSV export.")
    assets = Path(__file__).resolve().parent
    style = (assets / "workshop.css").read_text(encoding="utf-8")
    script = (assets / "workshop.js").read_text(encoding="utf-8")
    csp = (f"default-src 'none'; style-src {csp_hash(style)}; script-src {csp_hash(script)}; "
           "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
    connections, progress = [], None
    thesis, notice = "", ""
    nonce = secrets.token_urlsafe(24)

    def form(action, body, *, form_id=None):
        identity = f' id="{form_id}"' if form_id else ''
        return (f'<form{identity} method="post" action="/"><input type="hidden" name="nonce" value="{nonce}">'
                f'<input type="hidden" name="action" value="{action}">{body}</form>')

    def review_buttons(pick, *, from_list=False):
        return form('review', f'<input type="hidden" name="row" value="{pick["row"]}">'
                    + ('<input type="hidden" name="from_list" value="yes">' if from_list else '')
                    + '<div class="toolbar">'
                    + ''.join(f'<button name="decision" value="{decision}">{label}</button>'
                              for decision, label in (("keep", "Keep"), ("pass", "Pass"))
                              if decision != pick["decision"])
                    + '</div>')

    def page():
        parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">'
                 '<meta name="viewport" content="width=device-width, initial-scale=1">'
                 f'<title>LinkedIn prospect review</title><style>{style}</style></head><body><main>',
                 '<header><p class="eyebrow">Local outreach</p><h1>LinkedIn prospect review</h1>'
                 '<p class="muted">Find people to consider contacting. Nothing is sent to LinkedIn.</p></header>',
                 f'<p id="notice" role="status">{text(notice)}</p>']
        if progress is None:
            parts.append('<section class="panel"><h2>Import your export</h2>'
                         f'<p>CSV: <code>{text(path)}</code></p>'
                         + form('import', '<p><label class="check"><input type="checkbox" name="approve" '
                                'value="yes" required> I approve reading this export on this computer.</label></p>'
                                '<button class="primary">Import locally</button>') + '</section>')
        else:
            batches = progress["batches"]
            start = batches[-1]["end"] if batches else 0
            remaining = len(connections) - start
            picks_count = sum(len(batch["picks"]) for batch in batches)
            pending = [(i, rank, pick) for i, batch in enumerate(batches, 1)
                       for rank, pick in enumerate(batch["picks"], 1) if pick["decision"] == "pending"]
            parts.append(f'<section class="panel"><h2>Queue</h2><p><strong>{remaining:,} remaining · '
                         f'{start:,} evaluated</strong> of {len(connections):,} eligible connections.</p>'
                         f'<p>Batches evaluated: {len(batches):,} · {picks_count:,} shortlisted · '
                         f'{picks_count - len(pending):,} reviewed</p>')
            if connections:
                parts.append(f'<progress aria-label="Connections evaluated" '
                             f'value="{start}" max="{len(connections)}">{start}</progress>')
            parts.append('</section><div class="review-layout"><section id="active-review"><h2>Active review</h2>'
                         '<p class="review-jump"><a href="#evaluated-picks">Jump to evaluated picks</a></p>')
            if model and remaining:
                count = min(BATCH_SIZE, remaining)
                label = "Evaluate next" if batches else "Evaluate first"
                parts.append(form('go', '<label class="field">Search term '
                                  f'<input type="text" name="thesis" maxlength="800" required value="{text(thesis)}"></label>'
                                  f'<p id="go-disclosure" class="muted">Evaluating sends two requests per person for the next {count} '
                                  'profiles to OpenRouter and its serving provider '
                                  f'(<strong>{text(model)}</strong>): a profile summary, then alignment, evidence, and '
                                  'ability scores against the search term. Your OpenRouter account may be charged even if '
                                  'scoring fails. Names, emails and profile URLs stay local. A connection export usually '
                                  'contains only company and title; role history, education, and skills are included only '
                                  'when this export has them for that person. Company and title can still identify people.</p>'
                                  f'<button class="primary" aria-describedby="go-disclosure">{label} {count}</button> '
                                  '<span id="inference-progress" role="status"></span>', form_id='go'))
            elif remaining:
                parts.append('<p>Restart with <code>--model</code> to enable scoring.</p>')
            elif not connections:
                parts.append('<p>No eligible connections in this export. A connection needs a company or title.</p>')
            else:
                parts.append('<p>Queue complete. No connections left to evaluate.</p>')
            if pending:
                parts.append(f'<p><strong>{len(pending)} left to review.</strong> '
                             'Verify current roles and fit yourself. Keep or Pass moves a card out of active review.</p>')
                for i, rank, pick in pending:
                    batch = batches[i - 1]
                    row = connections[pick['row']]
                    parts.append(f'<article class="result"><h3>#{rank} · {pick["score"]} {text(row["name"] or "(no name)")}</h3>'
                                 f'<p>{role_and_company(row)}</p>'
                                 f'<p>Alignment {pick["alignment"]} · Evidence {pick["evidence"]} · Ability {pick["ability"]}</p>'
                                 f'<p>{text(pick["because"])}</p><p class="muted">Batch {i} · '
                                 f'Search term: {text(batch["thesis"])}</p>' + review_buttons(pick) + '</article>')
            elif batches:
                parts.append('<p>No picks left to review.</p>')
            else:
                parts.append('<p>No picks to review yet.</p>')
            parts.append('</section><section id="evaluated-picks"><h2>Evaluated picks</h2>'
                         '<p class="review-jump"><a href="#active-review">Back to active review</a></p>'
                         f'<p class="muted">Each batch scores up to {BATCH_SIZE} profiles. '
                         'The score is 10×alignment + 6×evidence + 4×ability. Highest score first.</p>')
            if not batches:
                parts.append('<p>No evaluated picks yet.</p>')
            for i in range(len(batches), 0, -1):
                batch = batches[i - 1]
                batch_count = batch["end"] - (batches[i - 2]["end"] if i > 1 else 0)
                parts.append(f'<div class="panel"><h3>Batch {i} · {len(batch["picks"])} of {batch_count} '
                             f'scored</h3><p class="muted">Search term: {text(batch["thesis"])}</p><ol class="picks">')
                for pick in batch['picks']:
                    row = connections[pick['row']]
                    parts.append(f'<li id="pick-{pick["row"]}"><strong>{pick["score"]} · {text(row["name"] or "(no name)")}</strong>'
                                 f' <span class="badge">{DECISIONS[pick["decision"]]}</span>'
                                 f'<p>{role_and_company(row)}</p>'
                                 f'<p>Alignment {pick["alignment"]} · Evidence {pick["evidence"]} · Ability {pick["ability"]}</p>'
                                 f'<p>{text(pick["because"])}</p>'
                                 + (review_buttons(pick, from_list=True) if pick["decision"] != "pending" else '')
                                 + '</li>')
                parts.append('</ol></div>')
            parts.append('</section></div>')
        parts.append(f'</main><script>{script}</script></body></html>')
        return '\n'.join(parts).encode()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Do not log paths, response details, or personal data.

        def valid_host(self):
            return self.path == "/" and self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def render(self):
            body = page()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", csp)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.valid_host():
                self.send_error(403)
                return
            self.render()

        def do_POST(self):
            nonlocal connections, progress, thesis, notice, nonce
            if not self.valid_host() or self.headers.get("Origin") != f"http://{self.headers['Host']}":
                self.send_error(403)
                return
            try:
                size = int(self.headers.get("Content-Length", ""))
                if not 0 < size <= 16_384 or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                    raise ValueError
                form_data = parse_qs(self.rfile.read(size).decode(), max_num_fields=8, keep_blank_values=True)
            except ValueError:
                self.send_error(400)
                return
            if form_data.get("nonce") != [nonce]:
                self.send_error(403)
                return
            nonce = secrets.token_urlsafe(24)  # A stale tab or resubmission cannot spend twice.

            def one(name):
                return form_data.get(name, [""])[0]

            action = one("action")
            location = "/"
            if action == "import" and one("approve") == "yes" and progress is None:
                try:
                    imported = read_connections(path)
                except (OSError, csv.Error, ValueError):
                    notice = "Import failed. Check the CSV path, encoding, and LinkedIn export headers."
                else:
                    try:
                        progress = load_progress(state_path, imported)
                    except (OSError, KeyError, TypeError, ValueError):
                        notice = "Could not load matching progress. Check the saved file or use a different --state path."
                    else:
                        connections = imported
                        if progress["batches"]:
                            thesis = progress["batches"][-1]["thesis"]
                        notice = f"Imported {len(connections):,} connections locally."
            elif action == "go" and progress is not None and model:
                batches = progress["batches"]
                start = batches[-1]["end"] if batches else 0
                batch = connections[start:start + BATCH_SIZE]
                if not batch:
                    self.send_error(400)
                    return
                thesis = one("thesis")
                try:
                    payload = prepare_input(thesis, batch)
                except ValueError as exc:
                    notice = f"Nothing sent. {exc}"
                else:
                    try:
                        result = asyncio.run(infer(payload, model=model))
                    except OpenAIError as exc:
                        status = getattr(exc, 'status_code', None)
                        detail = f'HTTP {status}' if isinstance(status, int) else type(exc).__name__
                        notice = f'OpenRouter request failed ({detail}). Batch not advanced. Check OpenRouter activity before retrying.'
                    except ValueError as exc:
                        detail = ('The selected model did not complete the scoring.' if str(exc) == 'The model did not finish the scoring.'
                                  else 'The selected model did not return a valid score.')
                        notice = f'{detail} Batch not advanced. Check OpenRouter activity before retrying.'
                    except OSError:
                        notice = 'Could not reach OpenRouter. Batch not advanced. Check OpenRouter activity before retrying.'
                    else:
                        updated = {**progress, "batches": [*batches, {
                            "end": start + len(batch), "thesis": payload["thesis"],
                            "picks": [{"row": start + item["id"] - 1, "decision": "pending",
                                       "alignment": item["alignment"], "evidence": item["evidence"],
                                       "ability": item["ability"], "score": item["score"], "because": item["because"]}
                                      for item in result["scores"]],
                        }]}
                        try:
                            save_progress(state_path, updated)
                        except OSError:
                            notice = ("Could not save the scores locally. Batch not advanced. Check the progress "
                                      "file location and any OpenRouter charge before retrying the same batch.")
                        else:
                            progress = updated
                            thesis = payload["thesis"]
                            notice = f"Evaluated {len(batch)} connections."
            elif action == "review" and progress is not None and progress["batches"]:
                batches = progress["batches"]
                decision, row = one("decision"), one("row")
                match = next((i for i, batch in enumerate(batches)
                              if any(str(pick["row"]) == row for pick in batch["picks"])), None)
                if decision not in {"keep", "pass"} or match is None:
                    self.send_error(400)
                    return
                batch = batches[match]
                picks = [{**pick, "decision": decision} if str(pick["row"]) == row else pick
                         for pick in batch["picks"]]
                updated = {**progress, "batches": [*batches[:match], {**batch, "picks": picks}, *batches[match + 1:]]}
                try:
                    save_progress(state_path, updated)
                except OSError:
                    notice = "Could not save the decision locally."
                else:
                    progress = updated
                    notice = "Decision saved locally."
                    location = f"/#pick-{row}" if one("from_list") == "yes" else "/#active-review"
            else:
                self.send_error(400)
                return
            self.send_response(303)
            self.send_header("Location", location)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--model", help="Exact OpenRouter model ID; omit to use local review only.")
    parser.add_argument("--state", type=Path, help="Local progress file; defaults to beside the CSV.")
    args = parser.parse_args()
    with make_server(port=args.port, path=args.csv.expanduser(), model=args.model,
                     state_path=args.state.expanduser() if args.state else None) as server:
        print(f"Open http://127.0.0.1:{server.server_port}/ (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
