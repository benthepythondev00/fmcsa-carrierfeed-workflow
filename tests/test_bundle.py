#!/usr/bin/env python3
"""Offline tests for the FMCSA CarrierFeed GitHub Action, CLI runner, Windmill script and bundle."""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNNER_PATH = ROOT / "scripts" / "fmcsa_carrierfeed_workflow.py"
WINDMILL_PATH = ROOT / "windmill" / "fmcsa_new_authorities.py"
SNAPSHOT_SCRIPT = ROOT / "scripts" / "generate_snapshot.py"
SERVICE_URL = "https://fmcsa.listingrail.com"
ACTION_NAME = "FMCSA CarrierFeed: New Motor Carrier Authority Feed"
API_KEY = "test-key"


def load_module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def preview_row(index: int = 1, **overrides) -> dict:
    row = {
        "dot_number": f"80000{index:02d}",
        "legal_name": f"Lone Star Freight {index} LLC",
        "dba_name": f"LSF {index}",
        "status_code": "A",
        "phy_city": "HOUSTON",
        "phy_state": "TX",
        "phy_zip": f"7700{index}-1234",
        "power_units": 4 + index,
        "truck_units": 3 + index,
        "total_drivers": 2 + index,
        "fleet_tier": "small_fleet",
        "hm_ind": "N",
        "cargo_types": ["General Freight"],
        "operation_class": "AUTHORIZED FOR HIRE",
        "add_date": "2026-12-14",
        "mcs150_date": "",
        "is_new_authority": True,
        "phone_masked": f"(361) •••-238{index}",
        "email_masked": f"zac•••@example{index}.com",
        "officer_masked": f"ZACKARY N{index}.",
        "has_phone": True,
        "has_email": True,
        "has_officer": True,
    }
    row.update(overrides)
    return row


def paid_row(index: int = 1, **overrides) -> dict:
    row = {
        "dot_number": f"90000{index:02d}",
        "legal_name": f"Gulf Coast Haulers {index} Inc",
        "dba_name": "GCH",
        "status_code": "A",
        "carrier_operation": "Interstate",
        "operation_class": "AUTHORIZED FOR HIRE",
        "phy_street": f"{index}00 Main St",
        "phy_city": "DALLAS",
        "phy_state": "TX",
        "phy_zip": "75201",
        "phy_country": "US",
        "phone": f"(214) 555-01{index:02d}",
        "email_address": f"owner{index}@example.com",
        "company_officer": f"Tamara Officer{index}",
        "power_units": 12 + index,
        "truck_units": 10 + index,
        "total_drivers": 8 + index,
        "fleetsize_code": "B",
        "fleet_tier": "mid_size",
        "hm_ind": "Y",
        "cargo_types": ["General Freight", "Hazmat"],
        "add_date": "2026-12-15",
        "mcs150_date": "2026-11-20",
        "is_new_authority": True,
        "first_seen_at": "2026-12-15T06:00:00Z",
        "last_seen_at": "2026-12-16T22:27:46Z",
    }
    row.update(overrides)
    return row


class MockState:
    def __init__(self, preview_rows=None, paid_rows=None):
        self.preview_rows = list(preview_rows if preview_rows is not None else [preview_row(1), preview_row(2)])
        self.paid_rows = list(paid_rows if paid_rows is not None else [paid_row(i) for i in range(1, 6)])
        self.requests: list[dict] = []
        self.fail_codes: list[int] = []


def make_handler(state: MockState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # noqa: A003
            return

        def _send(self, code: int, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            headers = {k.lower(): v for k, v in self.headers.items()}
            state.requests.append({"path": parsed.path, "query": query, "headers": headers})
            if state.fail_codes:
                code = state.fail_codes.pop(0)
                self._send(code, {"detail": f"injected HTTP {code}"})
                return
            if parsed.path == "/api/preview":
                rows = list(state.preview_rows)
                for key in ("state",):
                    if key in query and query[key][0].lower() != "all":
                        rows = [r for r in rows if str(r.get("phy_state", "")).upper() == query[key][0].upper()]
                limit = int(query.get("limit", ["25"])[0])
                self._send(200, {"count": len(rows[:limit]), "carriers": rows[:limit]})
                return
            if parsed.path == "/api/v1/carriers":
                if headers.get("x-api-key") != API_KEY:
                    self._send(401, {"detail": "Valid active API key required (pass X-API-Key header or ?api_key=)."})
                    return
                rows = list(state.paid_rows)
                offset = int(query.get("offset", ["0"])[0])
                limit = int(query.get("limit", ["100"])[0])
                chunk = rows[offset:offset + limit]
                self._send(200, {"plan": "starter", "count": len(chunk), "carriers": chunk})
                return
            self._send(404, {"detail": "Not Found"})

    return Handler


class ServerTestCase(unittest.TestCase):
    def start_server(self, state: MockState) -> tuple[ThreadingHTTPServer, threading.Thread, str]:
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return server, thread, f"http://127.0.0.1:{server.server_address[1]}"


class RunnerTests(ServerTestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = load_module("fmcsa_carrierfeed_workflow", RUNNER_PATH)

    def test_build_query_validation(self):
        q = self.runner.build_query(state="tx", fleet_tier="small_fleet", cargo="General Freight", authority_class="for_hire", days=30, min_power_units=5, limit=10, api_key="")
        self.assertEqual(q["tier"], "free_preview")
        self.assertEqual(q["state"], "TX")
        self.assertEqual(q["fleet_tier"], "small_fleet")
        self.assertEqual(q["authority_class"], "for_hire")
        self.assertEqual(q["days"], 30)
        self.assertEqual(q["min_power_units"], 5)
        self.assertEqual(q["limit"], 10)
        with self.assertRaises(ValueError):
            self.runner.build_query(state="Texas")
        with self.assertRaises(ValueError):
            self.runner.build_query(state="ZZ")
        with self.assertRaises(ValueError):
            self.runner.build_query(fleet_tier="huge")
        with self.assertRaises(ValueError):
            self.runner.build_query(authority_class="broker")
        with self.assertRaises(ValueError):
            self.runner.build_query(days=400)
        with self.assertRaises(ValueError):
            self.runner.build_query(min_power_units=-1)
        with self.assertRaises(ValueError):
            self.runner.build_query(limit=61)
        with self.assertRaises(ValueError):
            self.runner.build_query(dedupe_days=0)
        paid = self.runner.build_query(limit=5000, api_key="k")
        self.assertEqual(paid["tier"], "paid_api")
        with self.assertRaises(ValueError):
            self.runner.build_query(limit=5001, api_key="k")

    def test_api_params_preview_and_paid(self):
        preview = self.runner.build_query(state="TX", fleet_tier="owner_operator", cargo="Hazmat", authority_class="private", days=7, search="LLC", limit=5)
        params = self.runner.api_params(preview)
        self.assertEqual(params["state"], "TX")
        self.assertEqual(params["fleet_tier"], "owner_operator")
        self.assertEqual(params["cargo"], "Hazmat")
        self.assertEqual(params["authority_class"], "private")
        self.assertEqual(params["days"], "7")
        self.assertEqual(params["search"], "LLC")
        self.assertEqual(params["limit"], "5")
        self.assertNotIn("offset", params)
        paid = self.runner.build_query(api_key="k", limit=1500)
        paid_params = self.runner.api_params(paid, offset=1000, limit=500)
        self.assertEqual(paid_params["offset"], "1000")
        self.assertEqual(paid_params["limit"], "500")

    def test_normalize_preview_row_masks_contacts(self):
        row = self.runner.normalize_row(preview_row(1), "free_preview")
        self.assertEqual(row["dot_number"], "8000001")
        self.assertEqual(row["legal_name"], "Lone Star Freight 1 LLC")
        self.assertTrue(row["contact_masked"])
        self.assertEqual(row["data_tier"], "free_preview")
        self.assertIn("•••", row["phone"])
        self.assertEqual(row["power_units"], 5)
        self.assertEqual(row["cargo_types"], ["General Freight"])
        self.assertTrue(row["has_phone"])
        self.assertEqual(row["usdot_url"], "https://fmcsa.listingrail.com/usdot/8000001")
        masked = self.runner.normalize_row(preview_row(2, has_email=False, email_masked="x•••@example.com"), "free_preview")
        self.assertEqual(masked["email_address"], "")
        self.assertFalse(masked["has_email"])

    def test_normalize_paid_row_unmasked(self):
        row = self.runner.normalize_row(paid_row(1), "paid_api")
        self.assertFalse(row["contact_masked"])
        self.assertEqual(row["data_tier"], "paid_api")
        self.assertEqual(row["phone"], "(214) 555-0101")
        self.assertEqual(row["email_address"], "owner1@example.com")
        self.assertEqual(row["company_officer"], "Tamara Officer1")
        self.assertEqual(row["phy_street"], "100 Main St")
        self.assertEqual(row["power_units"], 13)
        self.assertEqual(row["cargo_types"], ["General Freight", "Hazmat"])
        self.assertTrue(row["hm_ind"] == "Y")
        self.assertTrue(row["has_phone"])
        self.assertEqual(row["fleet_tier"], "mid_size")
        string_cargo = self.runner.normalize_row(paid_row(2, cargo_types="General Freight; Hazmat"), "paid_api")
        self.assertEqual(string_cargo["cargo_types"], ["General Freight", "Hazmat"])

    def test_preview_fetch_passes_filters_and_omits_key(self):
        state = MockState(preview_rows=[preview_row(1), preview_row(2, phy_state="CA")])
        _, _, url = self.start_server(state)
        query = self.runner.build_query(state="TX", fleet_tier="small_fleet", cargo="General Freight", authority_class="for_hire", days=30, search="Lone", limit=5)
        rows, meta = self.runner.fetch_carriers(url, query, api_key="")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["dot_number"], "8000001")
        self.assertEqual(meta["pages"], 1)
        request = state.requests[0]
        self.assertEqual(request["path"], "/api/preview")
        self.assertEqual(request["query"]["state"], ["TX"])
        self.assertEqual(request["query"]["fleet_tier"], ["small_fleet"])
        self.assertEqual(request["query"]["authority_class"], ["for_hire"])
        self.assertEqual(request["query"]["days"], ["30"])
        self.assertEqual(request["query"]["search"], ["Lone"])
        self.assertNotIn("x-api-key", request["headers"])

    def test_paid_fetch_paginates_and_sends_header(self):
        state = MockState(paid_rows=[paid_row(i) for i in range(1, 8)])
        _, _, url = self.start_server(state)
        query = self.runner.build_query(api_key=API_KEY, state="TX", limit=5)
        rows, meta = self.runner.fetch_carriers(url, query, api_key=API_KEY, page_size=2)
        self.assertEqual(len(rows), 5)
        self.assertEqual(meta["plan"], "starter")
        self.assertEqual(meta["pages"], 3)
        self.assertEqual(state.requests[0]["headers"].get("x-api-key"), API_KEY)
        self.assertEqual(state.requests[0]["query"]["offset"], ["0"])
        self.assertEqual(state.requests[1]["query"]["offset"], ["2"])
        self.assertEqual(state.requests[2]["query"]["offset"], ["4"])
        self.assertEqual(rows[0]["data_tier"], "paid_api")
        self.assertFalse(rows[0]["contact_masked"])

    def test_paid_fetch_requires_key_and_reports_401(self):
        state = MockState()
        _, _, url = self.start_server(state)
        query = self.runner.build_query(api_key="wrong-key", limit=2)
        with self.assertRaises(self.runner.CarrierFeedError) as ctx:
            self.runner.fetch_carriers(url, query, api_key="wrong-key")
        self.assertIn("401", str(ctx.exception))
        self.assertIn("portal", str(ctx.exception))

    def test_retry_on_5xx_then_success(self):
        state = MockState(preview_rows=[preview_row(1)])
        state.fail_codes = [503]
        _, _, url = self.start_server(state)
        original_delay = self.runner.RETRY_BASE_DELAY
        self.runner.RETRY_BASE_DELAY = 0.01
        try:
            query = self.runner.build_query(limit=1)
            rows, _ = self.runner.fetch_carriers(url, query, api_key="")
        finally:
            self.runner.RETRY_BASE_DELAY = original_delay
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(state.requests), 2)

    def test_min_power_units_filter(self):
        state = MockState(preview_rows=[preview_row(1, power_units=2), preview_row(2, power_units=40)])
        _, _, url = self.start_server(state)
        query = self.runner.build_query(min_power_units=10, limit=5)
        rows, _ = self.runner.fetch_carriers(url, query)
        filtered, meta = self.runner.apply_filters(rows, query)
        self.assertEqual([r["power_units"] for r in filtered], [40])
        self.assertEqual(meta["min_power_units"], 10)

    def test_only_new_dedupe_and_state_prune(self):
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        fresh_seen = (now - timedelta(days=2)).isoformat().replace("+00:00", "Z")
        stale_seen = (now - timedelta(days=45)).isoformat().replace("+00:00", "Z")
        rows = [
            {"dot_number": "1001", "legal_name": "A", "add_date": "2026-12-15"},
            {"dot_number": "1002", "legal_name": "B", "add_date": "2026-12-15"},
            {"dot_number": "1003", "legal_name": "C", "add_date": "2026-12-15"},
        ]
        seen = {"1001": fresh_seen, "1003": stale_seen}
        fresh, updated = self.runner.dedupe_new(rows, seen, now=now, dedupe_days=30)
        self.assertEqual([r["dot_number"] for r in fresh], ["1002", "1003"])
        self.assertIn("1002", updated)
        self.assertIn("1001", updated)
        self.assertIn("1003", updated)
        self.assertNotEqual(updated["1003"], stale_seen)
        self.assertEqual(updated["1001"], fresh_seen)
        self.assertEqual(len(updated), 3)

    def test_digest_caps_rows_and_formats_contacts(self):
        query = self.runner.build_query(state="TX", fleet_tier="small_fleet", days=30, limit=30)
        rows = [self.runner.normalize_row(preview_row(i), "free_preview") for i in range(1, 31)]
        digest = self.runner.build_digest(rows, query)
        self.assertIn("30 new motor carrier authorities", digest)
        self.assertIn("Tier: free preview", digest)
        self.assertIn("contacts masked", digest)
        self.assertIn("... and 5 more rows", digest)
        self.assertTrue(digest.endswith("Powered by FMCSA CarrierFeed: https://fmcsa.listingrail.com/"))
        paid_query = self.runner.build_query(api_key="k", limit=2)
        paid_rows = [self.runner.normalize_row(paid_row(1), "paid_api")]
        paid_digest = self.runner.build_digest(paid_rows, paid_query, plan="starter")
        self.assertIn("Tier: paid API (unmasked contacts, plan starter)", paid_digest)
        self.assertIn("phone (214) 555-0101", paid_digest)
        self.assertIn("email owner1@example.com", paid_digest)
        self.assertIn("officer Tamara Officer1", paid_digest)
        empty = self.runner.build_digest([], query)
        self.assertIn("No new motor carrier authorities matched this run.", empty)

    def test_csv_columns_and_escaping(self):
        rows = [
            self.runner.normalize_row(preview_row(1, legal_name='Freight, "Quoted" LLC'), "free_preview"),
            self.runner.normalize_row(paid_row(1), "paid_api"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "out.csv"
            self.runner.write_csv_output(path, rows)
            with path.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                records = list(reader)
                self.assertEqual(reader.fieldnames, list(self.runner.CSV_FIELDS))
        self.assertEqual(records[0]["legal_name"], 'Freight, "Quoted" LLC')
        self.assertEqual(records[0]["contact_masked"], "true")
        self.assertEqual(records[1]["contact_masked"], "false")
        self.assertEqual(records[1]["cargo_types"], "General Freight; Hazmat")
        self.assertEqual(records[0]["usdot_url"], "https://fmcsa.listingrail.com/usdot/8000001")

    def test_github_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "github_output"
            self.runner.write_github_output(path, {"count": "2", "digest": "line 1\nline 2"})
            text = path.read_text(encoding="utf-8")
        self.assertIn("count=2\n", text)
        self.assertIn("digest<<fmcsa_carrierfeed_digest_eof\nline 1\nline 2\nfmcsa_carrierfeed_digest_eof\n", text)

    def test_cli_dry_run_and_live_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "seen.json"
            output_path = pathlib.Path(tmp) / "carriers.json"
            csv_path = pathlib.Path(tmp) / "carriers.csv"
            github_output = pathlib.Path(tmp) / "gh_out"
            env = {**os.environ, **{k: v for k, v in os.environ.items() if not k.startswith("FMCSA_")}}
            env["IE_PROBE"] = "1"
            dry = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH), "--dry-run", "--state", "TX", "--fleet-tier", "small_fleet",
                    "--cargo", "General Freight", "--authority-class", "for_hire", "--days", "30", "--search", "LLC",
                    "--min-power-units", "5", "--limit", "10", "--no-only-new",
                ],
                text=True, capture_output=True, env=env,
            )
            self.assertEqual(dry.returncode, 0, dry.stderr)
            payload = json.loads(dry.stdout)
            self.assertEqual(payload["tier"], "free_preview")
            self.assertEqual(payload["endpoint"], f"{SERVICE_URL}/api/preview")
            expected_query = {
                "tier": "free_preview", "state": "TX", "fleet_tier": "small_fleet", "cargo": "General Freight",
                "authority_class": "for_hire", "days": 30, "search": "LLC", "min_power_units": 5, "limit": 10,
                "only_new": False, "dedupe_days": 30,
            }
            self.assertEqual(payload["query"], expected_query)

            state = MockState(preview_rows=[preview_row(1), preview_row(2, phy_state="CA")])
            _, _, url = self.start_server(state)
            live = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH), "--service-url", url, "--state", "TX", "--limit", "5",
                    "--only-new", "--state-path", str(state_path), "--output", str(output_path),
                    "--csv-output", str(csv_path), "--github-output", str(github_output),
                ],
                text=True, capture_output=True, env=env,
            )
            self.assertEqual(live.returncode, 0, live.stderr)
            summary = json.loads(live.stdout)
            self.assertEqual(summary["count"], 1)
            self.assertEqual(summary["tier"], "free_preview")
            self.assertTrue(output_path.exists() and csv_path.exists() and github_output.exists())
            gh_text = github_output.read_text(encoding="utf-8")
            self.assertIn("count=1", gh_text)
            self.assertIn("tier=free_preview", gh_text)
            saved = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(saved[0]["dot_number"], "8000001")
            self.assertEqual(saved[0]["data_tier"], "free_preview")
            self.assertIn("8000001", state_path.read_text(encoding="utf-8"))

            paid = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH), "--service-url", url, "--api-key", API_KEY, "--limit", "2",
                    "--no-only-new", "--output", str(output_path), "--csv-output", str(csv_path),
                ],
                text=True, capture_output=True, env=env,
            )
            self.assertEqual(paid.returncode, 0, paid.stderr)
            paid_summary = json.loads(paid.stdout)
            self.assertEqual(paid_summary["tier"], "paid_api")
            self.assertEqual(paid_summary["plan"], "starter")
            self.assertEqual(paid_summary["count"], 2)
            self.assertFalse(json.loads(output_path.read_text(encoding="utf-8"))[0]["contact_masked"])

    def test_empty_run_still_succeeds(self):
        state = MockState(preview_rows=[])
        _, _, url = self.start_server(state)
        query = self.runner.build_query(limit=5)
        rows, meta = self.runner.fetch_carriers(url, query)
        self.assertEqual(rows, [])
        self.assertEqual(meta["pages"], 1)
        digest = self.runner.build_digest(rows, query)
        self.assertIn("No new motor carrier authorities matched this run.", digest)


class WindmillTests(ServerTestCase):
    @classmethod
    def setUpClass(cls):
        cls.windmill = load_module("fmcsa_new_authorities", WINDMILL_PATH)
        original = cls.windmill._time.sleep
        cls.windmill._time.sleep = lambda _seconds: None
        cls._original_sleep = original

    def test_windmill_script_free_and_paid(self):
        state = MockState(preview_rows=[preview_row(1), preview_row(2)], paid_rows=[paid_row(1), paid_row(2)])
        _, _, url = self.start_server(state)
        free = self.windmill.main(state="TX", fleet_tier="small_fleet", limit=2, only_new=False, base_url=url)
        self.assertEqual(free["tier"], "free_preview")
        self.assertEqual(free["count"], 2)
        self.assertEqual(free["carriers"][0]["contact_masked"], True)
        self.assertIn("contacts masked", free["digest"])
        self.assertEqual(state.requests[0]["path"], "/api/preview")
        self.assertNotIn("x-api-key", state.requests[0]["headers"])

        paid = self.windmill.main(state="TX", limit=2, api_key=API_KEY, only_new=False, min_power_units=14, base_url=url)
        self.assertEqual(paid["tier"], "paid_api")
        self.assertEqual(paid["plan"], "starter")
        self.assertEqual(paid["count"], 1)
        self.assertFalse(paid["carriers"][0]["contact_masked"])
        self.assertIn("min_power_units >= 14", " ".join(paid["filter_notes"]))
        self.assertEqual(state.requests[-1]["headers"].get("x-api-key"), API_KEY)

    def test_windmill_dedupe_state_and_validation(self):
        state = MockState(preview_rows=[preview_row(1), preview_row(2)])
        _, _, url = self.start_server(state)
        first = self.windmill.main(state="TX", limit=2, only_new=True, base_url=url)
        self.assertEqual(first["count"], 2)
        self.assertEqual(len(first["seen"]), 2)
        second = self.windmill.main(state="TX", limit=2, only_new=True, seen=first["seen"], base_url=url)
        self.assertEqual(second["count"], 0)
        wrapped = self.windmill.main(state="TX", limit=2, only_new=True, seen={"seen": first["seen"]}, base_url=url)
        self.assertEqual(wrapped["count"], 0)
        with self.assertRaises(ValueError):
            self.windmill.main(limit=61, base_url=url)
        with self.assertRaises(ValueError):
            self.windmill.main(dedupe_days=0, base_url=url)

    def test_windmill_error_messages(self):
        state = MockState()
        _, _, url = self.start_server(state)
        with self.assertRaises(self.windmill.CarrierFeedError) as ctx:
            self.windmill.main(api_key="bad", limit=1, only_new=False, base_url=url)
        self.assertIn("401", str(ctx.exception))


class BundleTests(unittest.TestCase):
    def test_action_metadata_matches_runner(self):
        text = (ROOT / "action.yml").read_text(encoding="utf-8")
        lines = text.splitlines()
        top = {}
        for line in lines:
            if line and not line.startswith(" ") and ":" in line:
                key, value = line.split(":", 1)
                top[key.strip()] = value.strip().strip('"')
        self.assertEqual(top.get("name"), ACTION_NAME)
        self.assertLessEqual(len(top.get("name", "")), 100)
        self.assertLessEqual(len(top.get("description", "")), 125)
        self.assertGreaterEqual(len(top.get("description", "")), 20)
        self.assertEqual(top.get("author"), "benthepythondev")
        self.assertIn("icon: database", text)
        self.assertIn("color: blue", text)
        self.assertIn("using: composite", text)
        self.assertIn("github.action_path", text)
        self.assertIn("--github-output", text)
        self.assertIn("steps.run.outputs.count", text)

        input_section = text.split("inputs:", 1)[1].split("outputs:", 1)[0]
        inputs = re.findall(r"^  (\w+):\n(?:    .*\n)+", input_section, re.M)
        self.assertEqual(len(inputs), 14)
        for name in inputs:
            match = re.search(rf"^  {name}:\n((?:    .*\n)+)", input_section, re.M)
            block = match.group(1) if match else ""
            self.assertIn("required: false", block, name)
            self.assertIn("default:", block, name)
            self.assertIn(f"FMCSA_{name.upper()}:", text, name)
            desc = block.split("description:", 1)[1].split("\n", 1)[0].strip()
            self.assertGreaterEqual(len(desc), 25, name)
        for output in ("count", "matched", "digest", "output_path", "csv_path", "tier"):
            self.assertIn(f"  {output}:", text.split("outputs:", 1)[1].split("runs:", 1)[0])
            self.assertIn(f"steps.run.outputs.{output}", text)

    def test_real_examples_shape(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["dot_number"], "8796552")
        self.assertEqual(rows[0]["phy_state"], "TX")
        self.assertEqual(rows[0]["legal_name"], "ROCKPORT MOVING COMPANY LLC")
        self.assertEqual(rows[0]["fleet_tier"], "small_fleet")
        self.assertTrue(rows[0]["contact_masked"])
        self.assertEqual(rows[0]["data_tier"], "free_preview")
        self.assertTrue(rows[0]["usdot_url"].startswith("https://fmcsa.listingrail.com/usdot/"))
        with (ROOT / "examples" / "real-run.csv").open(encoding="utf-8", newline="") as handle:
            csv_rows = list(csv.DictReader(handle))
        self.assertEqual(len(csv_rows), 5)
        self.assertEqual(csv_rows[0]["dot_number"], "8796552")
        input_json = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(input_json["state"], "TX")
        self.assertEqual(input_json["limit"], 5)

    def test_docs_listing_research_and_launch_plan(self):
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in ("# Listing research:", "## Search terms", "## Rivals", "## Applied", "## Feature baseline", "## AI search", "## Rank after live"):
            self.assertIn(heading, listing)
        self.assertGreaterEqual(listing.count("\n- `"), 3)
        self.assertIn("fmcsa github action", listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Questions this repository answers", readme)
        self.assertIn("FMCSA CarrierFeed: New Motor Carrier Authority Feed", readme)
        self.assertIn("$149/mo", readme)
        self.assertIn("$299/mo", readme)
        self.assertIn("https://fmcsa.listingrail.com/", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("# FMCSA CarrierFeed Workflow", llms)
        self.assertIn("6,895", llms)
        self.assertIn("$149/mo", llms)

    def test_snapshot_contract(self):
        snapshot_mod = load_module("generate_snapshot", SNAPSHOT_SCRIPT)
        snapshot = json.loads((ROOT / "data" / "service.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["service"], "FMCSA CarrierFeed")
        self.assertEqual(snapshot["service_url"], f"{SERVICE_URL}/")
        self.assertGreaterEqual(snapshot["stats"]["carriers"], 6895)
        self.assertEqual(snapshot["stats"]["states_covered"], 51)
        self.assertEqual(snapshot["plans"]["starter_monthly"]["price_usd"], 149)
        self.assertEqual(snapshot["plans"]["pro_monthly"]["price_usd"], 299)
        self.assertEqual(snapshot["plans"]["starter_annual"]["price_usd"], 1490)
        self.assertEqual(snapshot["plans"]["pro_annual"]["price_usd"], 2990)
        self.assertEqual(snapshot["preview_limit_max"], 60)
        self.assertEqual(snapshot["paid_carriers_limit_max"], 1000)
        for endpoint in ("/api/preview", "/api/v1/carriers", "/api/stats", "/api/usdot/{dot_number}", "/mcp"):
            self.assertIn(endpoint, snapshot["endpoints"])
        for field in snapshot_mod.REQUIRED_PREVIEW_FIELDS:
            self.assertIn(field, snapshot["preview_fields"])
        for field in snapshot_mod.REQUIRED_SAMPLE_FIELDS:
            self.assertIn(field, snapshot["paid_export_fields"])
        self.assertEqual(snapshot_mod.check_contract(snapshot, snapshot), [])
        mutated = json.loads(json.dumps(snapshot))
        mutated["plans"]["starter_monthly"]["price_usd"] = 999
        self.assertTrue(any("starter_monthly" in p for p in snapshot_mod.check_contract(snapshot, mutated)))
        mutated = json.loads(json.dumps(snapshot))
        mutated["preview_fields"] = ["dot_number"]
        self.assertTrue(any("preview field" in p for p in snapshot_mod.check_contract(snapshot, mutated)))

    def test_bundle_scan_no_prohibited_links_or_dashes(self):
        prohibited = ("github.io", "stripe.com", "gumroad.com", "rapidapi.com", "paypal.com", "lemonsqueezy", "apify_api_")
        checked = 0
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts or "__pycache__" in path.parts or ".run" in path.parts:
                continue
            checked += 1
            text = path.read_text(encoding="utf-8", errors="ignore")
            lowered = text.lower()
            for bad in prohibited:
                self.assertNotIn(bad, lowered, f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")
        self.assertGreaterEqual(checked, 15)

    def test_ci_workflow_runs_tests(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("python3 -m unittest discover -s tests -v", ci)
        self.assertIn("python3 -m compileall -q scripts windmill tests", ci)
        self.assertTrue((ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License"))


if __name__ == "__main__":
    unittest.main()
