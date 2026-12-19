#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "pretalx-conferences-monitor.json"
ACTOR_URL = "https://apify.com/benthepythondev/pretalx-conferences-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_pretalx_conferences.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_pretalx_conferences", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Send upcoming Pretalx conferences digest to Slack and Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Run Pretalx Conferences Scraper",
            "Filter conferences and build digest",
            "Send Slack digest",
            "Split conference rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set watch settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set watch settings"]["main"][0][0]["node"],
            "Run Pretalx Conferences Scraper",
        )
        self.assertEqual(
            self.workflow["connections"]["Run Pretalx Conferences Scraper"]["main"][0][0]["node"],
            "Filter conferences and build digest",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Filter conferences and build digest"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split conference rows"])
        self.assertEqual(
            self.workflow["connections"]["Split conference rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "maxResults": "number",
            "daysAhead": "number",
            "keywords": "string",
            "timezone": "string",
            "includePast": "boolean",
            "onlyNew": "boolean",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run Pretalx Conferences Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~pretalx-conferences-scraper/run-sync-get-dataset-items",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        self.assertIn("maxResults", body)
        self.assertEqual(params["options"]["timeout"], 300000)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_input_and_validation(self):
        self.assertEqual(self.runner.build_input(max_results=100), {"maxResults": 100})
        self.assertEqual(self.runner.build_input(), {"maxResults": 100})
        for bad in (0, 1001, "abc", True, -5, None):
            with self.assertRaises(ValueError):
                self.runner.build_input(max_results=bad)

    def test_runner_validate_filters(self):
        self.runner.validate_filters(days_ahead=180, keywords="python, django", timezone_filter="Europe/Berlin")
        self.runner.validate_filters(days_ahead=1)
        self.runner.validate_filters(days_ahead=3650)
        for bad in (
            {"days_ahead": 0},
            {"days_ahead": 3651},
            {"days_ahead": "abc"},
            {"days_ahead": True},
            {"days_ahead": 90, "keywords": "x" * 101},
            {"days_ahead": 90, "timezone_filter": "x" * 65},
        ):
            with self.assertRaises(ValueError):
                self.runner.validate_filters(**bad)
        self.assertEqual(self.runner.parse_keywords("python, django ,, "), ["python", "django"])
        self.assertEqual(self.runner.parse_keywords(""), [])

    def test_runner_parse_and_filters(self):
        today = date(2026, 12, 17)

        def offset(days):
            return (today + timedelta(days=days)).isoformat()

        rows = [
            {
                "slug": "pydata-summit",
                "date_from": offset(10),
                "date_to": offset(11),
                "timezone": "Europe/Berlin",
                "is_public": True,
                "en": "PyData Community Summit",
                "source": "pretalx Conference API",
                "scraped_at": "2026-12-17T07:57:37Z",
            },
            {
                "slug": "open-source-ai-workshop",
                "date_from": offset(100),
                "date_to": offset(100),
                "timezone": "America/New_York",
                "is_public": True,
                "en": "Open Source AI Workshop",
            },
            {"slug": "far-future", "date_from": offset(500), "date_to": offset(502), "timezone": "UTC", "en": "Far Future"},
            {"slug": "past-conf", "date_from": offset(-12), "date_to": offset(-10), "timezone": "UTC", "en": "Past Conference"},
            {"slug": "ongoing-conf", "date_from": offset(-1), "date_to": offset(2), "timezone": "Europe/Berlin", "en": "Ongoing Conf"},
            {"slug": "named-event", "date_from": offset(20), "date_to": offset(20), "timezone": "UTC", "name": {"de": "Konferenz"}},
            {"slug": "pydata-summit", "date_from": offset(10), "date_to": offset(11), "timezone": "Europe/Berlin", "en": "Duplicate"},
            {"status": "no_results"},
            {"slug": "missing-date", "en": "No date"},
            {"date_from": offset(5), "en": "No slug"},
        ]
        conferences = self.runner.parse_events(rows, days_ahead=180, today=today)
        self.assertEqual(
            [row["event_slug"] for row in conferences],
            ["ongoing-conf", "pydata-summit", "named-event", "open-source-ai-workshop"],
        )
        summit = conferences[1]
        self.assertEqual(summit["event_title"], "PyData Community Summit")
        self.assertEqual(summit["event_url"], "https://pretalx.com/pydata-summit/")
        self.assertEqual(summit["date_from"], offset(10))
        self.assertEqual(summit["date_to"], offset(11))
        self.assertEqual(summit["days_until"], 10)
        self.assertEqual(summit["duration_days"], 2)
        self.assertEqual(summit["status"], "upcoming")
        self.assertTrue(summit["is_public"])
        self.assertEqual(summit["source"], "pretalx Conference API")
        self.assertEqual(conferences[0]["status"], "ongoing")
        self.assertEqual(conferences[0]["days_until"], -1)
        self.assertEqual(conferences[2]["event_title"], "Konferenz")

        by_title = self.runner.parse_events(rows, days_ahead=180, keywords="pydata, workshop", today=today)
        self.assertEqual([row["event_slug"] for row in by_title], ["pydata-summit", "open-source-ai-workshop"])
        by_slug = self.runner.parse_events(rows, days_ahead=180, keywords="open-source", today=today)
        self.assertEqual([row["event_slug"] for row in by_slug], ["open-source-ai-workshop"])
        by_tz = self.runner.parse_events(rows, days_ahead=180, timezone_filter="europe/berlin", today=today)
        self.assertEqual([row["event_slug"] for row in by_tz], ["ongoing-conf", "pydata-summit"])
        short_window = self.runner.parse_events(rows, days_ahead=15, today=today)
        self.assertEqual([row["event_slug"] for row in short_window], ["ongoing-conf", "pydata-summit"])
        with_past = self.runner.parse_events(rows, days_ahead=180, include_past=True, today=today)
        self.assertIn("past-conf", [row["event_slug"] for row in with_past])
        self.assertEqual(next(row for row in with_past if row["event_slug"] == "past-conf")["status"], "past")

        self.assertEqual(len(self.runner.parse_events({"data": [rows[0]]}, days_ahead=180, today=today)), 1)
        self.assertEqual(len(self.runner.parse_events(rows[0], days_ahead=180, today=today)), 1)
        self.assertEqual(self.runner.parse_events("not-a-list", today=today), [])
        missing_to = self.runner.parse_events(
            [{"slug": "single-day", "date_from": offset(3), "en": "Single Day"}], today=today
        )
        self.assertEqual(missing_to[0]["date_to"], offset(3))
        self.assertEqual(missing_to[0]["duration_days"], 1)
        reversed_range = self.runner.parse_events(
            [{"slug": "reversed", "date_from": offset(5), "date_to": offset(2), "en": "Reversed"}], today=today
        )
        self.assertEqual(reversed_range[0]["date_to"], offset(5))
        minimal = self.runner.parse_events([{"slug": "bare", "date_from": offset(6)}], today=today)
        self.assertEqual(minimal[0]["event_title"], "Untitled event")
        self.assertEqual(minimal[0]["source"], "pretalx conference API")

    def test_runner_apply_seen(self):
        rows = [
            {"event_slug": "one"},
            {"event_slug": "two"},
        ]
        now_ms = 1_800_000_000_000
        seen = {"stale": now_ms - 400 * 24 * 60 * 60 * 1000, "bad": "not-a-timestamp"}
        fresh = self.runner.apply_seen(rows, seen, now_ms=now_ms)
        self.assertEqual([row["event_slug"] for row in fresh], ["one", "two"])
        self.assertEqual(seen, {"one": now_ms, "two": now_ms})
        self.assertEqual(self.runner.apply_seen(rows, seen, now_ms=now_ms), [])
        later = now_ms + 366 * 24 * 60 * 60 * 1000
        self.assertEqual([row["event_slug"] for row in self.runner.apply_seen(rows, seen, now_ms=later)], ["one", "two"])

    def test_runner_format_digest(self):
        raw = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        conferences = self.runner.parse_events(raw, days_ahead=365, today="2026-12-17")
        self.assertEqual(len(conferences), 3)
        scope = self.runner.build_scope(365)
        self.assertEqual(scope, "next 365 days")
        self.assertEqual(
            self.runner.build_scope(90, "python, ai", "Europe/Berlin", True),
            "next 90 days | keywords: python, ai | timezone: Europe/Berlin | include past",
        )
        digest = self.runner.format_digest(conferences, scope)
        self.assertIn("Pretalx conferences: 3 conferences (next 365 days)", digest)
        self.assertIn(
            "1. Rural History 2027\n2027-09-07 to 2027-09-10 | UTC | https://pretalx.com/upfhs/",
            digest,
        )
        self.assertIn(
            "2. VHB-TIE 2027\n2027-09-22 to 2027-09-24 | Europe/Berlin | https://pretalx.com/vhb-tie-2027/",
            digest,
        )
        self.assertIn(
            "3. TechSummit 2027 in Berlin\n2027-10-27 | Europe/Berlin | https://pretalx.com/techsummit-2027-berlin/",
            digest,
        )
        self.assertIn(f"Powered by {ACTOR_URL}", digest)
        single = self.runner.format_digest([conferences[0]], scope)
        self.assertIn("Pretalx conferences: 1 conference", single)
        self.assertIn("Pretalx conferences: 0 conferences", self.runner.format_digest([], scope))

    def test_runner_build_ics(self):
        raw = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        conferences = self.runner.parse_events(raw, days_ahead=365, today="2026-12-17")
        stamp = datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc)
        ics = self.runner.build_ics(conferences, now=stamp)
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertTrue(ics.endswith("END:VCALENDAR\r\n"))
        self.assertIn("PRODID:-//Pretalx Conferences Scraper//n8n workflow//EN", ics)
        self.assertIn("UID:techsummit-2027-berlin@pretalx.com", ics)
        self.assertIn("DTSTAMP:20261217T080000Z", ics)
        self.assertIn("DTSTART;VALUE=DATE:20271027", ics)
        self.assertIn("DTEND;VALUE=DATE:20271028", ics)
        self.assertIn("DTSTART;VALUE=DATE:20270922", ics)
        self.assertIn("DTEND;VALUE=DATE:20270925", ics)
        self.assertIn("SUMMARY:TechSummit 2027 in Berlin", ics)
        self.assertIn("URL:https://pretalx.com/techsummit-2027-berlin/", ics)
        self.assertIn(ACTOR_URL, ics)
        self.assertEqual(ics.count("BEGIN:VEVENT"), 3)
        escaped = self.runner.build_ics(
            [
                {
                    "event_slug": "talk",
                    "event_title": "Talk, Live; Q&A",
                    "event_url": "https://pretalx.com/talk/",
                    "date_from": "2027-01-02",
                    "date_to": "2027-01-02",
                    "timezone": "UTC",
                }
            ],
            now=stamp,
        )
        self.assertIn("SUMMARY:Talk\\, Live\\; Q&A", escaped)

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--max-results", "50", "--days-ahead", "90",
                "--keywords", "python, django", "--timezone", "Europe/Berlin",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"], {"maxResults": 50})
        self.assertEqual(
            data["filters"],
            {"daysAhead": 90, "keywords": ["python", "django"], "timezone": "Europe/Berlin", "includePast": False},
        )
        invalid = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--dry-run", "--max-results", "0"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("Invalid input", invalid.stderr)

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint_with_state(self):
        captured = {}
        today = datetime.now(timezone.utc).date()

        def offset(days):
            return (today + timedelta(days=days)).isoformat()

        rows = [
            {
                "slug": "pydata-summit",
                "date_from": offset(10),
                "date_to": offset(11),
                "timezone": "Europe/Berlin",
                "is_public": True,
                "en": "PyData Community Summit",
                "source": "pretalx Conference API",
                "scraped_at": "2026-12-17T07:57:37Z",
            },
            {
                "slug": "open-source-ai-workshop",
                "date_from": offset(20),
                "date_to": offset(20),
                "timezone": "America/New_York",
                "is_public": True,
                "en": "Open Source AI Workshop",
            },
        ]

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                captured["path"] = self.path
                captured["auth"] = self.headers.get("Authorization")
                captured["probe"] = self.headers.get("X-IE-Probe")
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = pathlib.Path(tmp)
                out_path = tmp_path / "conferences.json"
                ics_path = tmp_path / "conferences.ics"
                state_path = tmp_path / "state.json"
                gh_path = tmp_path / "github-output.txt"
                env = {k: v for k, v in os.environ.items() if k != "APIFY_TOKEN"}
                args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--max-results", "50",
                    "--days-ahead", "180",
                    "--keywords", "pydata",
                    "--state-file", str(state_path),
                    "--output", str(out_path),
                    "--ics", str(ics_path),
                    "--probe",
                ]
                proc = subprocess.run(
                    args + ["--github-output", str(gh_path)],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                    env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured["auth"], "Bearer test-token")
                self.assertEqual(captured["probe"], "1")
                self.assertIn("timeout=300", captured["path"])
                self.assertEqual(captured["body"], {"maxResults": 50})
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 1)
                self.assertEqual(written[0]["event_slug"], "pydata-summit")
                self.assertIn("DTSTART;VALUE=DATE:", ics_path.read_text(encoding="utf-8"))
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertIn("pydata-summit", state["seen"])
                self.assertNotIn("open-source-ai-workshop", state["seen"])
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=1", gh_text)
                self.assertIn("output_path=", gh_text)
                self.assertIn("ics_path=", gh_text)
                self.assertIn("PRETALX_EOF", gh_text)

                second_out = tmp_path / "conferences-2.json"
                second_gh = tmp_path / "github-output-2.txt"
                second_args = list(args)
                idx = second_args.index(str(out_path))
                second_args[idx] = str(second_out)
                proc = subprocess.run(
                    second_args + ["--github-output", str(second_gh)],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                    env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(second_out.read_text(encoding="utf-8")), [])
                self.assertIn("count=0", second_gh.read_text(encoding="utf-8"))
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            proc = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 3)
        required = {
            "slug", "date_to", "timezone", "date_from", "is_public", "en", "source", "scraped_at",
        }
        for row in rows:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertNotEqual(row.get("status"), "no_results")
        titles = {row["en"] for row in rows}
        self.assertIn("TechSummit 2027 in Berlin", titles)
        self.assertIn("VHB-TIE 2027", titles)
        self.assertIn("Rural History 2027", titles)
        input_data = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(input_data, {"maxResults": 3})
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/pretalx-conferences-scraper")
        self.assertEqual(snapshot["actor_id"], "K339RUIVVOvxtIO6G")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertIn("apify-default-dataset-item", prices)
        self.assertEqual(prices["apify-default-dataset-item"], 0.0025)
        self.assertEqual(prices["apify-actor-start"], 5e-05)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("n8n", readme)
        self.assertIn(ACTOR_URL, readme)
        self.assertIn("Import from File", readme)
        self.assertIn("Authorization: Bearer", readme)
        self.assertIn("GitHub Action", readme)
        self.assertIn("ICS", readme)
        self.assertIn("FAQ", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(ACTOR_URL, llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("using: composite", action)
        self.assertIn("apify_token", action)
        self.assertIn("github.action_path", action)
        self.assertIn("state_file", action)
        self.assertIn("output_path", action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in ("# Listing research:", "## Search terms", "## Rivals", "## Applied", "## Feature baseline", "## AI search (GEO/AEO)"):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in ("github.io", "stripe.com", "gumroad.com", "rapidapi.com", "paypal.com", "lemonsqueezy", "apify_api_"):
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
