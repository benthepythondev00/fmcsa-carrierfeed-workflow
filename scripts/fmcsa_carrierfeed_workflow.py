#!/usr/bin/env python3
"""Fetch newly authorized US DOT motor carriers from FMCSA CarrierFeed and save JSON, CSV and a digest.

Standard library only. Used by the composite GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE_URL = "https://fmcsa.listingrail.com"
PREVIEW_PATH = "/api/preview"
CARRIERS_PATH = "/api/v1/carriers"
PREVIEW_MAX_LIMIT = 60
PAID_PAGE_SIZE = 1000
PAID_MAX_LIMIT = 5000
FLEET_TIERS = ("all", "owner_operator", "small_fleet", "mid_size", "enterprise")
AUTHORITY_CLASSES = ("all", "for_hire", "private")
US_STATES = frozenset(
    {
        "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL",
        "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE",
        "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD",
        "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
    }
)
USER_AGENT = "fmcsa-carrierfeed-workflow/1.0 (+https://fmcsa.listingrail.com/)"
RETRY_BASE_DELAY = 1.0
RETRY_CODES = (429, 500, 502, 503, 504)
DIGEST_MAX_ROWS = 25
CSV_FIELDS = (
    "dot_number",
    "legal_name",
    "dba_name",
    "status_code",
    "add_date",
    "mcs150_date",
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
    "is_new_authority",
    "contact_masked",
    "data_tier",
    "usdot_url",
)


class CarrierFeedError(RuntimeError):
    """A request or response error from the FMCSA CarrierFeed API."""


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def to_int(value: object) -> int | None:
    if isinstance(value, bool) or value is None or clean(value) == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso_datetime(raw: object) -> datetime | None:
    text = clean(raw)
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def build_query(
    *,
    api_key: str = "",
    state: str = "",
    fleet_tier: str = "all",
    cargo: str = "all",
    authority_class: str = "all",
    days: object = 0,
    search: str = "",
    min_power_units: object = 0,
    limit: object = 25,
    only_new: bool = True,
    dedupe_days: object = 30,
) -> dict:
    key = clean(api_key)
    tier = "paid_api" if key else "free_preview"
    state_clean = clean(state).upper()
    if state_clean.lower() == "all":
        state_clean = ""
    if state_clean and (len(state_clean) != 2 or state_clean not in US_STATES):
        raise ValueError("state must be a two-letter US state code such as TX, or empty for all states")
    tier_clean = (clean(fleet_tier) or "all").lower().replace("-", "_")
    if tier_clean not in FLEET_TIERS:
        raise ValueError("fleet_tier must be one of: " + ", ".join(FLEET_TIERS))
    cargo_clean = clean(cargo)
    if cargo_clean.lower() == "all":
        cargo_clean = ""
    if len(cargo_clean) > 80:
        raise ValueError("cargo must be 80 characters or fewer")
    authority_clean = (clean(authority_class) or "all").lower().replace("-", "_")
    if authority_clean not in AUTHORITY_CLASSES:
        raise ValueError("authority_class must be one of: " + ", ".join(AUTHORITY_CLASSES))
    if isinstance(days, bool):
        raise ValueError("days must be an integer between 0 and 365")
    try:
        days_int = int(days or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("days must be an integer between 0 and 365") from exc
    if not 0 <= days_int <= 365:
        raise ValueError("days must be between 0 and 365")
    search_clean = clean(search)
    if len(search_clean) > 80:
        raise ValueError("search must be 80 characters or fewer")
    if isinstance(min_power_units, bool):
        raise ValueError("min_power_units must be an integer of 0 or more")
    try:
        min_units = int(min_power_units or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("min_power_units must be an integer of 0 or more") from exc
    if min_units < 0:
        raise ValueError("min_power_units must be 0 or more")
    if isinstance(limit, bool):
        raise ValueError("limit must be an integer")
    try:
        limit_int = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError("limit must be an integer") from exc
    max_limit = PAID_MAX_LIMIT if tier == "paid_api" else PREVIEW_MAX_LIMIT
    if not 1 <= limit_int <= max_limit:
        if tier == "free_preview" and limit_int > PREVIEW_MAX_LIMIT:
            raise ValueError(
                f"limit must be 1 to {PREVIEW_MAX_LIMIT} for the free preview; an API key raises it to {PAID_MAX_LIMIT}"
            )
        raise ValueError(f"limit must be between 1 and {max_limit}")
    if isinstance(dedupe_days, bool):
        raise ValueError("dedupe_days must be an integer between 1 and 3650")
    try:
        dedupe_int = int(dedupe_days)
    except (TypeError, ValueError) as exc:
        raise ValueError("dedupe_days must be an integer between 1 and 3650") from exc
    if not 1 <= dedupe_int <= 3650:
        raise ValueError("dedupe_days must be between 1 and 3650")
    return {
        "tier": tier,
        "state": state_clean,
        "fleet_tier": tier_clean,
        "cargo": cargo_clean,
        "authority_class": authority_clean,
        "days": days_int,
        "search": search_clean,
        "min_power_units": min_units,
        "limit": limit_int,
        "only_new": bool(only_new),
        "dedupe_days": dedupe_int,
    }


def api_params(query: dict, *, offset: int = 0, limit: int | None = None) -> dict:
    params: dict = {}
    if query["state"]:
        params["state"] = query["state"]
    if query["fleet_tier"] != "all":
        params["fleet_tier"] = query["fleet_tier"]
    if query["cargo"]:
        params["cargo"] = query["cargo"]
    if query["authority_class"] != "all":
        params["authority_class"] = query["authority_class"]
    if query["days"] > 0:
        params["days"] = str(query["days"])
    if query["search"]:
        params["search"] = query["search"]
    params["limit"] = str(limit if limit is not None else query["limit"])
    if query["tier"] == "paid_api":
        params["offset"] = str(offset)
    return params


def _http_error_message(code: int, body: str) -> str:
    detail = ""
    try:
        parsed = json.loads(body)
        if isinstance(parsed, dict):
            raw = parsed.get("detail")
            if isinstance(raw, list):
                detail = "; ".join(
                    str(item.get("msg") or item.get("loc") or item) if isinstance(item, dict) else str(item)
                    for item in raw
                )
            elif raw is not None:
                detail = str(raw)
            elif parsed.get("message"):
                detail = str(parsed.get("message"))
    except (ValueError, TypeError):
        pass
    detail = clean(detail)[:300]
    if code == 401:
        return (
            "FMCSA CarrierFeed API key is invalid or inactive (HTTP 401). Leave api_key empty for the free preview "
            "or check the key in https://fmcsa.listingrail.com/portal"
        )
    if code == 429:
        return "FMCSA CarrierFeed rate limit reached (HTTP 429). Try again later or use a smaller limit"
    if code == 422 and detail:
        return f"FMCSA CarrierFeed rejected a request parameter (HTTP 422): {detail}"
    return f"FMCSA CarrierFeed API error (HTTP {code})" + (f": {detail}" if detail else "")


def request_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    retries: int = 3,
) -> dict:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if os.environ.get("IE_PROBE") == "1":
        request_headers["X-IE-Probe"] = "1"
    if headers:
        request_headers.update(headers)
    last_error = ""
    for attempt in range(1, retries + 1):
        request = urllib.request.Request(url, headers=request_headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise CarrierFeedError("FMCSA CarrierFeed returned an unexpected response shape")
            return parsed
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            if exc.code in RETRY_CODES and attempt < retries:
                time.sleep(RETRY_BASE_DELAY * attempt)
                last_error = f"HTTP {exc.code}"
                continue
            raise CarrierFeedError(_http_error_message(exc.code, body)) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = str(getattr(exc, "reason", exc))
            if attempt < retries:
                time.sleep(RETRY_BASE_DELAY * attempt)
                continue
            raise CarrierFeedError(f"FMCSA CarrierFeed request failed after {retries} attempts: {last_error[:200]}") from None
        except json.JSONDecodeError:
            raise CarrierFeedError("FMCSA CarrierFeed returned a response that is not valid JSON") from None
    raise CarrierFeedError(f"FMCSA CarrierFeed request failed: {last_error[:200]}")


def normalize_row(row: dict, tier: str) -> dict:
    preview = tier == "free_preview"
    raw_cargo = row.get("cargo_types")
    if isinstance(raw_cargo, str):
        cargo = [part.strip() for part in raw_cargo.replace(",", ";").split(";") if part.strip()]
    elif isinstance(raw_cargo, list):
        cargo = [clean(part) for part in raw_cargo if clean(part)]
    else:
        cargo = []
    if preview:
        phone = clean(row.get("phone_masked")) or clean(row.get("phone"))
        email = clean(row.get("email_masked")) or clean(row.get("email_address"))
        officer = clean(row.get("officer_masked")) or clean(row.get("company_officer"))
    else:
        phone = clean(row.get("phone"))
        email = clean(row.get("email_address"))
        officer = clean(row.get("company_officer"))
    has_phone = row.get("has_phone") if isinstance(row.get("has_phone"), bool) else bool(phone)
    has_email = row.get("has_email") if isinstance(row.get("has_email"), bool) else bool(email)
    has_officer = row.get("has_officer") if isinstance(row.get("has_officer"), bool) else bool(officer)
    if preview and not has_phone:
        phone = ""
    if preview and not has_email:
        email = ""
    if preview and not has_officer:
        officer = ""
    dot = clean(row.get("dot_number"))
    power_units = to_int(row.get("power_units"))
    truck_units = to_int(row.get("truck_units"))
    total_drivers = to_int(row.get("total_drivers"))
    return {
        "dot_number": dot,
        "legal_name": clean(row.get("legal_name")),
        "dba_name": clean(row.get("dba_name")),
        "status_code": clean(row.get("status_code")) or "A",
        "operation_class": clean(row.get("operation_class")),
        "phy_street": clean(row.get("phy_street")),
        "phy_city": clean(row.get("phy_city")),
        "phy_state": clean(row.get("phy_state")).upper(),
        "phy_zip": clean(row.get("phy_zip")),
        "phone": phone,
        "email_address": email,
        "company_officer": officer,
        "power_units": power_units if power_units is not None else 0,
        "truck_units": truck_units if truck_units is not None else 0,
        "total_drivers": total_drivers if total_drivers is not None else 0,
        "fleet_tier": clean(row.get("fleet_tier")) or "owner_operator",
        "hm_ind": clean(row.get("hm_ind")) or "N",
        "cargo_types": cargo,
        "add_date": clean(row.get("add_date")),
        "mcs150_date": clean(row.get("mcs150_date")),
        "is_new_authority": row.get("is_new_authority") if isinstance(row.get("is_new_authority"), bool) else True,
        "has_phone": has_phone,
        "has_email": has_email,
        "has_officer": has_officer,
        "contact_masked": preview,
        "data_tier": tier,
        "usdot_url": f"https://fmcsa.listingrail.com/usdot/{dot}" if dot else "",
    }


def fetch_carriers(
    service_url: str,
    query: dict,
    api_key: str = "",
    *,
    page_size: int | None = None,
) -> tuple[list[dict], dict]:
    base = clean(service_url).rstrip("/") or BASE_URL
    key = clean(api_key)
    if query["tier"] == "free_preview":
        params = api_params(query)
        url = f"{base}{PREVIEW_PATH}?{urllib.parse.urlencode(params)}"
        payload = request_json(url)
        rows = payload.get("carriers")
        if not isinstance(rows, list):
            raise CarrierFeedError("FMCSA CarrierFeed preview response did not include a carriers list")
        normalized = [normalize_row(row, "free_preview") for row in rows if isinstance(row, dict)]
        return normalized, {"plan": "", "pages": 1, "raw_count": len(rows)}
    if not key:
        raise CarrierFeedError("An API key is required for the paid carrier endpoint")
    size = page_size or PAID_PAGE_SIZE
    if not 1 <= size <= PAID_PAGE_SIZE:
        raise ValueError(f"page_size must be between 1 and {PAID_PAGE_SIZE}")
    target = query["limit"]
    collected: list[dict] = []
    seen_keys: set[str] = set()
    offset = 0
    pages = 0
    plan = ""
    while len(collected) < target:
        want = min(size, target - len(collected))
        params = api_params(query, offset=offset, limit=want)
        url = f"{base}{CARRIERS_PATH}?{urllib.parse.urlencode(params)}"
        payload = request_json(url, headers={"X-API-Key": key})
        rows = payload.get("carriers")
        if not isinstance(rows, list):
            raise CarrierFeedError("FMCSA CarrierFeed carriers response did not include a carriers list")
        plan = clean(payload.get("plan")) or plan
        pages += 1
        for row in rows:
            if not isinstance(row, dict):
                continue
            normalized = normalize_row(row, "paid_api")
            dedupe_key = normalized["dot_number"] or f"{normalized['legal_name']}|{normalized['add_date']}"
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)
            collected.append(normalized)
            if len(collected) >= target:
                break
        if not rows or len(rows) < want:
            break
        offset += len(rows)
    return collected[:target], {"plan": plan, "pages": pages, "raw_count": len(collected)}


def apply_filters(rows: list[dict], query: dict) -> tuple[list[dict], dict]:
    filtered = list(rows)
    meta: dict = {}
    if query["min_power_units"] > 0:
        cutoff = query["min_power_units"]
        filtered = [row for row in filtered if int(row.get("power_units") or 0) >= cutoff]
        meta["min_power_units"] = cutoff
    return filtered, meta


def load_seen(path: str | pathlib.Path) -> dict:
    file_path = pathlib.Path(path)
    if not file_path.exists():
        return {}
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"state file is not valid JSON: {file_path}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("seen"), dict):
        raise ValueError(f"state file must hold a seen object: {file_path}")
    return dict(data["seen"])


def save_seen(path: str | pathlib.Path, seen: dict) -> None:
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"seen": seen}, indent=2, sort_keys=True) + "\n"
    tmp_path = file_path.with_name(file_path.name + ".tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    os.replace(tmp_path, file_path)


def dedupe_new(
    rows: list[dict],
    seen: dict,
    *,
    now: datetime,
    dedupe_days: int,
) -> tuple[list[dict], dict]:
    cutoff = now - timedelta(days=dedupe_days)
    kept: dict[str, str] = {}
    for key, raw_ts in seen.items():
        parsed = parse_iso_datetime(raw_ts)
        if parsed is not None and parsed >= cutoff:
            kept[str(key)] = parsed.isoformat().replace("+00:00", "Z")
    fresh: list[dict] = []
    stamp = now.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    for row in rows:
        key = row["dot_number"] or f"{row['legal_name']}|{row['add_date']}"
        if key in kept:
            continue
        kept[key] = stamp
        fresh.append(row)
    return fresh, kept


def build_digest(rows: list[dict], query: dict, *, plan: str = "") -> str:
    count = len(rows)
    noun = "authority" if count == 1 else "authorities"
    lines = [f"FMCSA CarrierFeed: {count} new motor carrier {noun}"]
    if query["tier"] == "free_preview":
        lines.append(
            "Tier: free preview (contact details are masked; add an API key for unmasked phone, email and officer "
            "and up to 5000 rows per run)"
        )
    else:
        lines.append("Tier: paid API (unmasked contacts" + (f", plan {plan}" if plan else "") + ")")
    query_bits = []
    if query["state"]:
        query_bits.append(f"state={query['state']}")
    if query["fleet_tier"] != "all":
        query_bits.append(f"fleet_tier={query['fleet_tier']}")
    if query["cargo"]:
        query_bits.append(f"cargo={query['cargo']}")
    if query["authority_class"] != "all":
        query_bits.append(f"authority_class={query['authority_class']}")
    if query["days"] > 0:
        query_bits.append(f"days={query['days']}")
    if query["search"]:
        query_bits.append(f"search={query['search']}")
    if query["min_power_units"] > 0:
        query_bits.append(f"min_power_units={query['min_power_units']}")
    query_bits.append(f"limit={query['limit']}")
    lines.append("Query: " + ", ".join(query_bits))
    if not rows:
        lines.append("No new motor carrier authorities matched this run.")
    for index, row in enumerate(rows[:DIGEST_MAX_ROWS], start=1):
        place = ", ".join(part for part in (row.get("phy_city"), row.get("phy_state")) if part) or "location not stated"
        cargo = ", ".join((row.get("cargo_types") or [])[:3]) or "cargo not stated"
        if row.get("contact_masked"):
            contact = "contacts masked"
        else:
            parts = []
            if row.get("phone"):
                parts.append(f"phone {row['phone']}")
            if row.get("email_address"):
                parts.append(f"email {row['email_address']}")
            if row.get("company_officer"):
                parts.append(f"officer {row['company_officer']}")
            contact = "; ".join(parts) or "no contact on file"
        lines.append(
            f"{index}. {row.get('legal_name') or 'Unnamed carrier'} (DOT {row.get('dot_number') or 'unknown'}) | "
            f"{place} | {row.get('power_units', 0)} power units | {row.get('fleet_tier') or 'tier unknown'} | {cargo} | "
            f"added {row.get('add_date') or 'unknown'} | {contact} | {row.get('usdot_url') or 'https://fmcsa.listingrail.com/'}"
        )
    if count > DIGEST_MAX_ROWS:
        lines.append(f"... and {count - DIGEST_MAX_ROWS} more rows in the JSON and CSV output.")
    lines.append("Powered by FMCSA CarrierFeed: https://fmcsa.listingrail.com/")
    return "\n".join(lines)


def write_text(path: str | pathlib.Path, content: str) -> None:
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")


def write_json_output(path: str | pathlib.Path, rows: list[dict]) -> None:
    write_text(path, json.dumps(rows, indent=2, ensure_ascii=False) + "\n")


def write_csv_output(path: str | pathlib.Path, rows: list[dict]) -> None:
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_FIELDS))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "dot_number": row.get("dot_number") or "",
                    "legal_name": row.get("legal_name") or "",
                    "dba_name": row.get("dba_name") or "",
                    "status_code": row.get("status_code") or "",
                    "add_date": row.get("add_date") or "",
                    "mcs150_date": row.get("mcs150_date") or "",
                    "phy_street": row.get("phy_street") or "",
                    "phy_city": row.get("phy_city") or "",
                    "phy_state": row.get("phy_state") or "",
                    "phy_zip": row.get("phy_zip") or "",
                    "phone": row.get("phone") or "",
                    "email_address": row.get("email_address") or "",
                    "company_officer": row.get("company_officer") or "",
                    "power_units": row.get("power_units", 0),
                    "truck_units": row.get("truck_units", 0),
                    "total_drivers": row.get("total_drivers", 0),
                    "fleet_tier": row.get("fleet_tier") or "",
                    "hm_ind": row.get("hm_ind") or "",
                    "cargo_types": "; ".join(row.get("cargo_types") or []),
                    "operation_class": row.get("operation_class") or "",
                    "is_new_authority": "true" if row.get("is_new_authority") else "false",
                    "contact_masked": "true" if row.get("contact_masked") else "false",
                    "data_tier": row.get("data_tier") or "",
                    "usdot_url": row.get("usdot_url") or "",
                }
            )


def write_github_output(path: str | pathlib.Path, outputs: dict) -> None:
    if not clean(path):
        return
    file_path = pathlib.Path(path)
    if file_path.parent and not file_path.parent.exists():
        file_path.parent.mkdir(parents=True, exist_ok=True)
    chunks = []
    for key, value in outputs.items():
        text = str(value)
        if "\n" in text:
            delimiter = f"fmcsa_carrierfeed_{key}_eof"
            while delimiter in text:
                delimiter += "_x"
            chunks.append(f"{key}<<{delimiter}\n{text}\n{delimiter}\n")
        else:
            chunks.append(f"{key}={text}\n")
    with file_path.open("a", encoding="utf-8") as handle:
        handle.write("".join(chunks))


def run_workflow(
    *,
    service_url: str = BASE_URL,
    api_key: str = "",
    state: str = "",
    fleet_tier: str = "all",
    cargo: str = "all",
    authority_class: str = "all",
    days: object = 0,
    search: str = "",
    min_power_units: object = 0,
    limit: object = 25,
    only_new: bool = True,
    state_path: str = "fmcsa-carrierfeed-seen.json",
    dedupe_days: object = 30,
    output_path: str = "fmcsa-carrierfeed-carriers.json",
    csv_path: str = "fmcsa-carrierfeed-carriers.csv",
    github_output: str = "",
    now: datetime | None = None,
    page_size: int | None = None,
) -> dict:
    query = build_query(
        api_key=api_key,
        state=state,
        fleet_tier=fleet_tier,
        cargo=cargo,
        authority_class=authority_class,
        days=days,
        search=search,
        min_power_units=min_power_units,
        limit=limit,
        only_new=only_new,
        dedupe_days=dedupe_days,
    )
    rows, meta = fetch_carriers(service_url, query, api_key, page_size=page_size)
    filtered, filter_meta = apply_filters(rows, query)
    if query["only_new"]:
        seen = load_seen(state_path)
        fresh_rows, updated_seen = dedupe_new(
            filtered,
            seen,
            now=now or utc_now(),
            dedupe_days=query["dedupe_days"],
        )
        save_seen(state_path, updated_seen)
    else:
        fresh_rows = filtered
    digest = build_digest(fresh_rows, query, plan=meta.get("plan", ""))
    write_json_output(output_path, fresh_rows)
    write_csv_output(csv_path, fresh_rows)
    summary = {
        "tier": query["tier"],
        "count": len(fresh_rows),
        "matched_before_dedupe": len(filtered),
        "plan": meta.get("plan", ""),
        "pages": meta.get("pages", 1),
        "query": query,
        "filters": filter_meta,
        "digest": digest,
        "output_path": str(output_path),
        "csv_path": str(csv_path),
        "state_path": str(state_path) if query["only_new"] else "",
    }
    if clean(github_output):
        write_github_output(
            github_output,
            {
                "count": len(fresh_rows),
                "matched": len(filtered),
                "digest": digest,
                "output_path": str(output_path),
                "csv_path": str(csv_path),
                "tier": query["tier"],
            },
        )
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch newly authorized US DOT motor carriers from FMCSA CarrierFeed and save JSON, CSV and a digest."
    )
    parser.add_argument("--service-url", default=os.environ.get("FMCSA_URL") or BASE_URL)
    parser.add_argument("--api-key", default=os.environ.get("FMCSA_API_KEY", ""))
    parser.add_argument("--state", default=os.environ.get("FMCSA_STATE", ""))
    parser.add_argument("--fleet-tier", default=os.environ.get("FMCSA_FLEET_TIER", "all"))
    parser.add_argument("--cargo", default=os.environ.get("FMCSA_CARGO", "all"))
    parser.add_argument("--authority-class", default=os.environ.get("FMCSA_AUTHORITY_CLASS", "all"))
    parser.add_argument("--days", default=os.environ.get("FMCSA_DAYS", "0"))
    parser.add_argument("--search", default=os.environ.get("FMCSA_SEARCH", ""))
    parser.add_argument("--min-power-units", default=os.environ.get("FMCSA_MIN_POWER_UNITS", "0"))
    parser.add_argument("--limit", default=os.environ.get("FMCSA_LIMIT", "25"))
    parser.add_argument(
        "--only-new",
        action=argparse.BooleanOptionalAction,
        default=env_bool("FMCSA_ONLY_NEW", True),
    )
    parser.add_argument("--state-path", default=os.environ.get("FMCSA_STATE_PATH", "fmcsa-carrierfeed-seen.json"))
    parser.add_argument("--dedupe-days", default=os.environ.get("FMCSA_DEDUPE_DAYS", "30"))
    parser.add_argument("--output", default=os.environ.get("FMCSA_OUTPUT_PATH", "fmcsa-carrierfeed-carriers.json"))
    parser.add_argument("--csv-output", default=os.environ.get("FMCSA_CSV_PATH", "fmcsa-carrierfeed-carriers.csv"))
    parser.add_argument("--github-output", default=os.environ.get("GITHUB_OUTPUT", ""))
    parser.add_argument("--dry-run", action="store_true", help="Print the resolved query and endpoint without calling the API")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    env_key = os.environ.get("FMCSA_API_KEY") if not args.api_key else args.api_key
    try:
        query = build_query(
            api_key=env_key or "",
            state=args.state,
            fleet_tier=args.fleet_tier,
            cargo=args.cargo,
            authority_class=args.authority_class,
            days=args.days,
            search=args.search,
            min_power_units=args.min_power_units,
            limit=args.limit,
            only_new=args.only_new,
            dedupe_days=args.dedupe_days,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if args.dry_run:
        base = clean(args.service_url).rstrip("/") or BASE_URL
        path = PREVIEW_PATH if query["tier"] == "free_preview" else CARRIERS_PATH
        payload = {
            "tier": query["tier"],
            "endpoint": f"{base}{path}",
            "params": api_params(query),
            "query": query,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    try:
        summary = run_workflow(
            service_url=args.service_url,
            api_key=env_key or "",
            state=args.state,
            fleet_tier=args.fleet_tier,
            cargo=args.cargo,
            authority_class=args.authority_class,
            days=args.days,
            search=args.search,
            min_power_units=args.min_power_units,
            limit=args.limit,
            only_new=args.only_new,
            state_path=args.state_path,
            dedupe_days=args.dedupe_days,
            output_path=args.output,
            csv_path=args.csv_output,
            github_output=args.github_output,
        )
    except (ValueError, CarrierFeedError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
