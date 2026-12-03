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
from prospects import BATCH_SIZE, OPENROUTER, openrouter_client, prepare_input, read_connections, score_prospects, score_total

SEARCH = "ai for healthcare"
SUMMARY = {"current_role": "Analyst", "earlier_roles": [], "skills": [], "education": [], "evidence": ["Listed role only"]}


def sample(path, *, count=1):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file).writerows([["Notes: synthetic fixture"], [],
            ["First Name", "Last Name", "URL", "Email Address", "Company", "Position", "Connected On"],
            ["Example", "Person", "https://example.invalid/person", "example@example.invalid",
             "Example Ceramics", "Research Lead", "1 Jan 2000"]])
        csv.writer(file).writerows([f"Synthetic {i}", "Person", "https://example.invalid/row", "row@example.invalid",
                                    f"Company {i}", "Analyst", "1 Jan 2000"] for i in range(1, count))


def completion(result):
    body = {"id": "test", "object": "chat.completion", "created": 0, "model": "fixture-model",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(result)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}
    return httpx.Response(200, headers={"content-type": "application/json"},
                          stream=httpx.ByteStream(json.dumps(body).encode()))


def alignment_for(company):
    if company == "Example Ceramics":
        return 5
    match = re.search(r"(\d+)$", company)
    return int(match.group(1)) % 5 if match else 1


def response_for(request, *, invalid=False):
    sent = json.loads(request.content)
    system = sent["messages"][0]["content"]
    user = json.loads(sent["messages"][1]["content"])
    if system.startswith("Summarize"):
        return completion({**SUMMARY, "current_role": user.get("company") or user.get("position") or "Analyst"})
    if invalid:
        return completion({"alignment": 9, "evidence": 3, "ability": 2, "because": "Not a valid mark."})
    company = user["summary"]["current_role"]
    return completion({"alignment": alignment_for(company), "evidence": 3, "ability": 2,
                       "because": "The summary lists a role related to the search term."})


class ProspectWorkflowTest(unittest.IsolatedAsyncioTestCase):
    def test_score_total_uses_the_rubric_weights(self):
        self.assertEqual(score_total(5, 5, 5), 100)
        self.assertEqual(score_total(5, 3, 2), 76)
        self.assertEqual(score_total(0, 0, 0), 0)

    def test_csv_profile_keeps_contact_fields_local_and_attaches_only_the_matching_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            path = directory / "Connections.csv"
            sample(path, count=2)
            (directory / "Profile.csv").write_text(
                "First Name,Last Name,Headline,Summary\n"
                "Example,Person,Health AI lead,Builds diagnostic models. See https://example.invalid/about\n",
                encoding="utf-8")
            (directory / "Positions.csv").write_text(
                "Company Name,Title,Description\nMayo Clinic,Research Lead,Clinical models\n", encoding="utf-8")
            (directory / "Education.csv").write_text(
                "School Name,Degree Name,Notes\nExample University,MS,Health informatics\n", encoding="utf-8")
            (directory / "Skills.csv").write_text("Name\nMachine learning\n", encoding="utf-8")
            (directory / "Certifications.csv").write_text(
                "Name,Url,Authority\nHealth AI certificate,https://example.invalid/cert,Example Board\n",
                encoding="utf-8")
            rows = read_connections(path)
        self.assertEqual(rows[0]["profile"]["about"], "Builds diagnostic models. See")
        self.assertEqual(rows[0]["profile"]["positions"][0]["company"], "Mayo Clinic")
        self.assertEqual(rows[0]["profile"]["skills"], ["Machine learning"])
        self.assertEqual(rows[0]["profile"]["education"][0]["degree"], "MS")
        self.assertEqual(rows[0]["profile"]["certifications"][0]["authority"], "Example Board")
        self.assertEqual(rows[1]["profile"]["positions"], [])
        self.assertNotIn("example.invalid", json.dumps(rows))
        payload = prepare_input(SEARCH, rows[:1])
        self.assertNotIn("Example Person", json.dumps(payload))
        self.assertNotIn("@", json.dumps(payload))
        self.assertEqual(payload["thesis"], SEARCH)
        for unsafe in ("Private at a@b.invalid", "See https://example.invalid", "See example.invalid/path"):
            with self.assertRaises(ValueError):
                prepare_input(unsafe, rows[:1])

    async def test_two_calls_score_and_sort_by_recomputed_total(self):
        requests = []

        async def dispatch(_, request):
            requests.append(request)
            return response_for(request)

        profiles = [
            {"id": 1, "profile": {"company": "Example Ceramics", "position": "Research Lead"}},
            {"id": 2, "profile": {"company": "Company 4", "position": "Analyst"}},
        ]
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", dispatch):
            async with openrouter_client("synthetic-customer") as client:
                result = await score_prospects({"thesis": SEARCH, "prospects": profiles},
                                                client=client, model="fixture-model", openrouter=True)
        self.assertEqual([item["id"] for item in result["scores"]], [1, 2])
        self.assertEqual(result["scores"][0]["score"], 76)
        self.assertEqual(result["scores"][0]["alignment"], 5)
        self.assertEqual(len(requests), 4)
        first, second = (json.loads(request.content) for request in requests[:2])
        self.assertTrue(first["messages"][0]["content"].startswith("Summarize"))
        self.assertNotIn("ai for healthcare", first["messages"][1]["content"])
        self.assertIn("search_term", second["messages"][1]["content"])
        self.assertNotIn("Example Person", first["messages"][1]["content"])
        self.assertFalse(first["provider"]["allow_fallbacks"])

    async def test_invalid_mark_and_failed_request_do_not_retry(self):
        invalid = []

        async def dispatch(_, request):
            invalid.append(request)
            return response_for(request, invalid=len(invalid) == 2)

        failed = AsyncMock(return_value=httpx.Response(503, stream=httpx.ByteStream(b"unavailable")))
        profile = {"thesis": SEARCH, "prospects": [
            {"id": 1, "profile": {"company": "Example Ceramics", "position": "Research Lead"}}]}
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", dispatch):
            async with openrouter_client("synthetic-customer") as client:
                with self.assertRaises(ValueError):
                    await score_prospects(profile, client=client, model="fixture-model")
        self.assertEqual(len(invalid), 2)
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", failed):
            async with openrouter_client("synthetic-customer") as client:
                with self.assertRaises(APIStatusError):
                    await score_prospects(profile, client=client, model="fixture-model", openrouter=True)
        failed.assert_awaited_once()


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
        invalid = True

        async def dispatch(_, request):
            requests.append(request)
            if invalid and len(requests) == 2:
                return response_for(request, invalid=True)
            return response_for(request)

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"OR_API_KEY": "synthetic"}, clear=True), \
                patch.object(httpx.AsyncHTTPTransport, "handle_async_request", dispatch):
            path = Path(directory) / "Connections.csv"
            state = Path(directory) / "progress.json"
            sample(path, count=BATCH_SIZE + 2)
            with local_ui(path, "fixture-model", state) as (client, post):
                page = post("import", approve="yes")
                self.assertIn(f"next {BATCH_SIZE}", page)
                self.assertIn("two requests", page)
                self.assertIn("may be charged", page)
                self.assertNotIn("Example Person", page)
                page = post("go", thesis="Private user@example.invalid")
                self.assertIn("Nothing sent", page)
                self.assertEqual(requests, [])
                page = post("go", thesis=SEARCH)
                self.assertIn("Batch not advanced", page)
                self.assertIn(f"{BATCH_SIZE + 2} remaining · 0 evaluated", page)
                self.assertFalse(state.exists())
                nonce = re.search(r'name="nonce" value="([^"]+)"', page)[1]
                page = post("go", thesis=SEARCH, nonce=nonce)
                post("go", thesis=SEARCH, nonce=nonce, status=403)
                self.assertIn(f"2 remaining · {BATCH_SIZE} evaluated", page)
                self.assertLess(page.index("76 · Example Person"), page.index("66 · Synthetic 4 Person"))
                self.assertIn("Alignment 5 · Evidence 3 · Ability 2", page)
                self.assertEqual(page.count('class="result"'), BATCH_SIZE)
                invalid = False
                post("review", row="2", decision="keep")
                page = post("review", row="0", decision="pass")
                self.assertIn("Passed", page)
                self.assertNotIn("76 · Example Person", page.split('id="active-review"')[1].split('id="evaluated-picks"')[0])
                self.assertIn(f"{BATCH_SIZE - 2} left to review", page)
                self.assertNotIn("Synthetic", state.read_text())
            with local_ui(path, state_path=state) as (_, post):
                page = post("import", approve="yes")
                self.assertIn("Passed", page)
                self.assertNotIn('id="go"', page)
                post("go", thesis=SEARCH, status=400)
            with local_ui(path, "fixture-model", state) as (_, post):
                page = post("import", approve="yes")
                self.assertIn("2 remaining", page)
                page = post("go", thesis=SEARCH)
                self.assertIn("0 remaining", page)
                self.assertIn("Queue complete", page)
                self.assertNotIn('id="go"', page)
            sample(path, count=3)
            with local_ui(path, "fixture-model", state) as (_, post):
                self.assertIn("Could not load matching progress", post("import", approve="yes"))
        summaries = [json.loads(json.loads(request.content)["messages"][1]["content"])
                     for request in requests if json.loads(request.content)["messages"][0]["content"].startswith("Summarize")]
        self.assertEqual(summaries[0], summaries[1])
        self.assertNotIn("name", json.dumps(summaries[0]))
