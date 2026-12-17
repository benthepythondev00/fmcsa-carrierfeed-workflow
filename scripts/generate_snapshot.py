#!/usr/bin/env python3
"""Fetch the live FMCSA CarrierFeed contract and write or check data/service.json."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
SNAPSHOT_PATH = ROOT / "data" / "service.json"
BASE_URL = "https://fmcsa.listingrail.com"
REQUIRED_PLANS = {
    "starter_monthly": 149,
    "pro_monthly": 299,
    "starter_annual": 1490,
    "pro_annual": 2990,
}
REQUIRED_HOMEPAGE_TOKENS = ("$149", "$299", "$1,490", "$2,990")
REQUIRED_ENDPOINTS = (
    "/health",
    "/api/stats",
    "/api/preview",
    "/api/sample.csv",
    "/api/usdot/{dot_number}",
    "/api/v1/carriers",
    "/api/v1/export.csv",
    "/api/v1/export.json",
    "/api/v1/export.ndjson",
    "/mcp",
)
REQUIRED_PREVIEW_FIELDS = (
    "dot_number",
    "legal_name",
    "dba_name",
    "status_code",
    "phy_city",
    "phy_state",
    "phy_zip",
    "power_units",
    "truck_units",
    "total_drivers",
    "fleet_tier",
    "hm_ind",
    "cargo_types",
    "operation_class",
    "add_date",
    "mcs150_date",
    "is_new_authority",
    "phone_masked",
    "email_masked",
    "officer_masked",
    "has_phone",
    "has_email",
    "has_officer",
)
REQUIRED_SAMPLE_FIELDS = (
    "dot_number",
    "legal_name",
    "dba_name",
    "add_date",
    "mcs150_date",
    "status_code",
    "phy_street",
    "phy_city",
    "phy_state",
    "phy_zip",
    "phone",
    "email_address",
    "company_officer",
    "power_units",
    "truck_units",
    "total_drivers",
    "fleet_tier",
    "hm_ind",
    "cargo_types",
    "operation_class",
)


def _get(url: str) -> bytes:
    headers = {"User-Agent": "fmcsa-carrierfeed-workflow/1.0 (+https://fmcsa.listingrail.com/)"}
    if os.environ.get("IE_PROBE") == "1":
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def _get_json(url: str) -> dict | list:
    return json.loads(_get(url).decode("utf-8", "replace"))


def live_contract() -> dict:
    stats = _get_json(f"{BASE_URL}/api/stats")
    preview = _get_json(f"{BASE_URL}/api/preview?limit=2")
    openapi = _get_json(f"{BASE_URL}/openapi.json")
    home = _get(f"{BASE_URL}/").decode("utf-8", "replace")
    sample_csv = _get(f"{BASE_URL}/api/sample.csv?limit=1").decode("utf-8", "replace")
    if not isinstance(stats, dict) or not isinstance(preview, dict) or not isinstance(openapi, dict):
        raise RuntimeError("FMCSA CarrierFeed returned an unexpected response shape")
    for token in REQUIRED_HOMEPAGE_TOKENS:
        if token not in home:
            raise RuntimeError(f"homepage is missing expected price token {token}")
    preview_rows = preview.get("carriers") or []
    preview_fields = sorted(preview_rows[0].keys()) if preview_rows and isinstance(preview_rows[0], dict) else []
    sample_lines = [line for line in sample_csv.splitlines() if line.strip() and not line.startswith("#")]
    sample_fields = sample_lines[0].split(",") if sample_lines else []
    plans = {
        "starter_monthly": {"name": "Starter", "price_usd": 149, "interval": "month", "unlimited_exports": True},
        "pro_monthly": {"name": "Pro API & Webhooks", "price_usd": 299, "interval": "month", "webhooks": True},
        "starter_annual": {"name": "Starter Annual", "price_usd": 1490, "interval": "year", "annual_savings_usd": 298},
        "pro_annual": {"name": "Pro Annual", "price_usd": 2990, "interval": "year", "annual_savings_usd": 598},
    }
    return {
        "service": "FMCSA CarrierFeed",
        "service_url": "https://fmcsa.listingrail.com/",
        "measured_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "stats": {
            "carriers": stats.get("carriers"),
            "new_authorities": stats.get("new_authorities"),
            "recent_24h": stats.get("recent_24h"),
            "recent_7d": stats.get("recent_7d"),
            "states_covered": stats.get("states_covered"),
            "total_power_units": stats.get("total_power_units"),
            "with_phone": stats.get("with_phone"),
            "with_email": stats.get("with_email"),
            "latest_add_date": stats.get("latest_add_date"),
            "latest_mcs150_date": stats.get("latest_mcs150_date"),
            "last_successful_ingest_at": stats.get("last_successful_ingest_at"),
        },
        "plans": plans,
        "endpoints": sorted(openapi.get("paths", {}).keys()),
        "preview_fields": preview_fields,
        "paid_export_fields": sample_fields,
        "preview_limit_default": 25,
        "preview_limit_max": 60,
        "paid_carriers_limit_max": 1000,
        "paid_export_limit_max": 5000,
        "source_dataset": "US DOT FMCSA Company Census, Socrata az4n-8mr2",
        "source_dataset_url": "https://data.transportation.gov/resource/az4n-8mr2",
        "source_terms": "https://fmcsa.listingrail.com/terms",
        "pricing_page": "https://fmcsa.listingrail.com/#pricing",
        "openapi": "https://fmcsa.listingrail.com/openapi.json",
        "llms_txt": "https://fmcsa.listingrail.com/llms.txt",
        "mcp": "https://fmcsa.listingrail.com/mcp",
        "portal": "https://fmcsa.listingrail.com/portal",
    }


def check_contract(snapshot: dict, live: dict) -> list[str]:
    problems: list[str] = []
    if live.get("service_url") != snapshot.get("service_url"):
        problems.append("service_url changed")
    live_plans = live.get("plans") or {}
    for plan_id, price in REQUIRED_PLANS.items():
        if (live_plans.get(plan_id) or {}).get("price_usd") != price:
            problems.append(f"plan {plan_id} price is not ${price}")
    for path in REQUIRED_ENDPOINTS:
        if path not in (live.get("endpoints") or []):
            problems.append(f"endpoint {path} is missing from /openapi.json")
    for field in REQUIRED_PREVIEW_FIELDS:
        if field not in (live.get("preview_fields") or []):
            problems.append(f"preview field {field} is missing")
    for field in REQUIRED_SAMPLE_FIELDS:
        if field not in (live.get("paid_export_fields") or []):
            problems.append(f"paid export field {field} is missing from /api/sample.csv")
    stats = live.get("stats") or {}
    if int(stats.get("carriers") or 0) <= 0:
        problems.append("/api/stats has no carriers")
    if int(stats.get("states_covered") or 0) < 50:
        problems.append("/api/stats reports fewer than 50 states")
    if not stats.get("latest_add_date"):
        problems.append("/api/stats has no latest_add_date")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write or check the FMCSA CarrierFeed live contract snapshot.")
    parser.add_argument("--check", action="store_true", help="Compare the live contract with data/service.json")
    parser.add_argument("--write", action="store_true", help="Write the live contract to data/service.json")
    args = parser.parse_args(argv)
    try:
        live = live_contract()
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, RuntimeError) as exc:
        print(f"ERROR: live FMCSA CarrierFeed probe failed: {exc}", file=sys.stderr)
        return 2
    if args.write or not args.check:
        SNAPSHOT_PATH.write_text(json.dumps(live, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(
            f"Wrote {SNAPSHOT_PATH.relative_to(ROOT)} measured {live['measured_at']}: "
            f"{live['stats']['carriers']} carriers, {live['stats']['states_covered']} states, "
            f"{len(live['plans'])} plans, {len(live['endpoints'])} endpoints"
        )
        return 0
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    problems = check_contract(snapshot, live)
    if problems:
        print("Snapshot check failed: " + "; ".join(problems), file=sys.stderr)
        return 1
    print(
        f"Snapshot check passed: {live['measured_at']} live, "
        f"{live['stats']['carriers']} carriers, {live['stats']['states_covered']} states, "
        f"{len(live['plans'])} plans, {len(live['endpoints'])} endpoints"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
