import csv
import json
import os
import re
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from openai import APIStatusError

from app import make_server
from prospects import OPENROUTER, openrouter_client, prepare_input, rank_prospects, read_connections

RESULT = {"ranking": [1]}
VALUE = {"thesis": "Seed funding for recycled ceramics", "prospects": [
    {"id": 1, "company": "Example Ceramics", "position": "Research Lead"}]}


def sample(path, *, count=1):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file).writerows([["Notes: synthetic fixture"], [],
            ["First Name", "Last Name", "URL", "Email Address", "Company", "Position", "Connected On"],
            ["Example", "Person", "https://example.invalid/person", "example@example.invalid",
             "Example Ceramics", "Research Lead", "1 Jan 2000"]])
        csv.writer(file).writerows([f"Synthetic {i}", "Person", "https://example.invalid/row", "row@example.invalid",
                                    f"Company {i}", "Analyst", "1 Jan 2000"] for i in range(1, count))


def completion(result=RESULT):
    body = {"id": "test", "object": "chat.completion", "created": 0, "model": "fixture-model",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(result)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}
    return httpx.Response(200, headers={"content-type": "application/json"},
                          stream=httpx.ByteStream(json.dumps(body).encode()))


class ProspectWorkflowTest(unittest.IsolatedAsyncioTestCase):
    def test_csv_to_minimal_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Connections.csv"
            sample(path)
            rows = read_connections(path)
        self.assertEqual(rows, [{"name": "Example Person", "company": "Example Ceramics", "position": "Research Lead"}])
        self.assertEqual(prepare_input(VALUE["thesis"], rows), VALUE)
        for unsafe in ("Private at a@b.invalid", "See https://example.invalid", "See example.invalid/path"):
            with self.assertRaises(ValueError):
                prepare_input(unsafe, rows)
            with self.assertRaises(ValueError):
                prepare_input(VALUE["thesis"], [{**rows[0], "company": unsafe}])

    async def test_model_order_is_retained_and_duplicate_ids_are_rejected(self):
        value = {**VALUE, "prospects": [*VALUE["prospects"], {"id": 2, "company": "Second Example", "position": "Analyst"}]}
        first, second = 1, 2
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", AsyncMock(side_effect=[
                completion({"ranking": [second, first]}), completion({"ranking": [first, first]})])):
            async with openrouter_client("synthetic-customer") as client:
                self.assertEqual(await rank_prospects(value, client=client, model="fixture-model"),
                                 {"ranking": [second, first]})
                with self.assertRaises(ValueError):
                    await rank_prospects(value, client=client, model="fixture-model")

    async def test_openrouter_failed_request_does_not_retry(self):
        request = AsyncMock(return_value=httpx.Response(503, stream=httpx.ByteStream(b"unavailable")))
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", request):
            async with openrouter_client("synthetic-customer") as client:
                with self.assertRaises(APIStatusError):
                    await rank_prospects(VALUE, client=client, model="fixture-model", openrouter=True)
        request.assert_awaited_once()


@contextmanager
def local_ui(path, model=None, state_path=None):
    with make_server(port=0, path=path, model=model, state_path=state_path) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            with httpx.Client(base_url=origin, trust_env=False, headers={"Origin": origin}) as client:
                def post(action, *, nonce=None, status=200, **fields):
                    if nonce is None:
                        nonce = re.search(r'name="nonce" value="([^"]+)"', client.get("/").text)[1]
                    response = client.post("/", data={"action": action, "nonce": nonce, **fields}, follow_redirects=True)
                    if response.status_code != status:
                        raise AssertionError(f"Expected {status}, got {response.status_code}")
                    return response.text

                yield client, post
        finally:
            server.shutdown()
            thread.join()


class ProspectLocalUiTest(unittest.TestCase):
    def test_import_is_local_and_no_model_cannot_go(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Connections.csv"
            sample(path, count=1014)
            with local_ui(path) as (client, post):
                self.assertNotIn("Example Person", client.get("/").text)
                forged = client.post("/", headers={"Origin": "https://example.invalid"}, data={"action": "import"})
                self.assertEqual(forged.status_code, 403)
                post("import", status=400)
                page = post("import", approve="yes")
                self.assertIn("1,014 remaining · 0 evaluated", page)
                self.assertNotIn("Synthetic 1013 Person", page)
                self.assertNotIn('id="go"', page)
                self.assertFalse(path.with_suffix(".prospects.json").exists())

    def test_go_retries_same_rows_after_failure_then_advances_and_survives_restart(self):
        requests = []

        async def dispatch(_, request):
            requests.append(request)
            return completion({"ranking": {
                1: [40, 2, 2, 5, 8],  # Duplicate IDs: no usable top five.
                2: [40, 1, 2, 5, 8],
                3: [3, 1, 2],
            }[len(requests)]})

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"OR_API_KEY": "synthetic"}, clear=True), \
                patch.object(httpx.AsyncHTTPTransport, "handle_async_request", dispatch):
            path = Path(directory) / "Connections.csv"
            state = Path(directory) / "progress.json"
            sample(path, count=43)
            with local_ui(path, "fixture-model", state) as (client, post):
                page = post("import", approve="yes")
                self.assertIn("next 40", page)
                self.assertIn("Evaluating sends", page)
                self.assertIn("may be charged", page)
                self.assertNotIn("Preview", page)
                self.assertNotIn("Example Person", page)
                page = post("go", thesis="Private user@example.invalid")
                self.assertIn("Nothing sent", page)
                self.assertEqual(requests, [])
                page = post("go", thesis=VALUE["thesis"])
                self.assertIn("Batch not advanced", page)
                self.assertIn("43 remaining · 0 evaluated", page)
                self.assertFalse(state.exists())
                nonce = re.search(r'name="nonce" value="([^"]+)"', page)[1]
                page = post("go", thesis=VALUE["thesis"], nonce=nonce)
                post("go", thesis=VALUE["thesis"], nonce=nonce, status=403)
                self.assertIn("3 remaining · 40 evaluated", page)
                self.assertIn("Top 5 of 40 evaluated", page)
                self.assertEqual(page.count('id="go"'), 1)
                self.assertNotIn("<details", page)
                self.assertEqual(page.count('class="result"'), 5)
                self.assertLess(page.index("#1 Synthetic 39 Person"), page.index("#2 Example Person"))
                for absent in ("Synthetic 3 Person", "Synthetic 40 Person", "example.invalid", "draft", "score"):
                    self.assertNotIn(absent, page)
                post("review", row="2", decision="keep", status=400)  # Not a ranked row.
                page = post("review", row="39", decision="keep")
                self.assertIn("Kept", page)
                self.assertNotIn('#1 Synthetic 39 Person', page)
                self.assertIn('4 left to review', page)
                page = post('review', row='0', decision='pass')
                self.assertNotIn('#2 Example Person', page)
                self.assertIn('3 left to review', page)
                self.assertIn('Evaluate next 3', page)
                self.assertNotIn("Synthetic", state.read_text())
            with local_ui(path, state_path=state) as (_, post):
                page = post("import", approve="yes")
                self.assertIn("Kept", page)
                self.assertNotIn('id="go"', page)
                post("go", thesis=VALUE["thesis"], status=400)
            with local_ui(path, "fixture-model", state) as (client, post):
                self.assertNotIn("Synthetic 39 Person", client.get("/").text)
                page = post("import", approve="yes")
                self.assertIn("3 remaining · 40 evaluated", page)
                self.assertIn("Kept", page)
                page = post("go", thesis=VALUE["thesis"])
                self.assertIn("0 remaining · 43 evaluated", page)
                self.assertIn("Queue complete", page)
                self.assertEqual(page.count('class="result"'), 6)
                self.assertLess(page.index("#1 Synthetic 42 Person"), page.index("#2 Synthetic 40 Person"))
                self.assertIn("Top 3 of 3 evaluated", page)
                self.assertNotIn('id="go"', page)
                evaluated = page.split('id="evaluated-picks"')[1]
                self.assertIn("Kept", evaluated)
                self.assertIn("Passed", evaluated)
                page = post("review", row="1", decision="keep")  # Pending pick from batch one.
                self.assertIn("5 left to review", page)
                self.assertNotIn("#3 Synthetic 1 Person", page)
                page = post("review", row="39", decision="pass", from_list="yes")
                self.assertRegex(page, r'id="pick-39"[^<]*<strong>Synthetic 39 Person</strong> <span class="badge">Passed')
                post("go", thesis=VALUE["thesis"], status=400)
            sample(path, count=3)
            with local_ui(path, "fixture-model", state) as (_, post):
                self.assertIn("Could not load matching progress", post("import", approve="yes"))
                post("go", thesis=VALUE["thesis"], status=400)
        self.assertEqual(len(requests), 3)
        sent = [json.loads(request.content) for request in requests]
        self.assertEqual(sent[0], sent[1])
        for request, body in zip(requests, sent):
            self.assertEqual(str(request.url), OPENROUTER + "/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer synthetic")
            self.assertFalse(body["provider"]["allow_fallbacks"])
        payloads = [json.loads(body["messages"][1]["content"]) for body in sent]
        self.assertEqual(payloads[0], {"thesis": VALUE["thesis"], "prospects": [
            *VALUE["prospects"], *({"id": i + 1, "company": f"Company {i}", "position": "Analyst"}
                                   for i in range(1, 40)),
        ]})
        self.assertEqual(payloads[-1], {"thesis": VALUE["thesis"], "prospects": [
            {"id": i + 1, "company": f"Company {40 + i}", "position": "Analyst"} for i in range(3)
        ]})
