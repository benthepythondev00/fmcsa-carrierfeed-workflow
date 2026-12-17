#!/usr/bin/env python3
"""Windmill script: fetch newly authorized US DOT motor carriers from FMCSA CarrierFeed.

Paste this file into a Windmill Python script (standard library only, no requirements)
or import it with the Windmill CLI. Call main(...) with the inputs defined below.
"""
from __future__ import annotations

import json
import os
import time as _time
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
USER_AGENT = "fmcsa-carrierfeed-windmill/1.0 (+https://fmcsa.listingrail.com/)"
RETRY_BASE_DELAY = 1.0
RETRY_CODES = (429, 500, 502, 503, 504)


class CarrierFeedError(RuntimeError):
    """A request or response error from the FMCSA CarrierFeed API."""


def _clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _to_int(value: object) -> int | None:
    if isinstance(value, bool) or value is None or _clean(value) == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _request_json(url: str, headers: dict[str, str] | None = None, retries: int = 3) -> dict:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if os.environ.get("IE_PROBE") == "1":
        request_headers["X-IE-Probe"] = "1"
    if headers:
        request_headers.update(headers)
    last_error = ""
    for attempt in range(1, retries + 1):
        request = urllib.request.Request(url, headers=request_headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8", "replace"))
            if not isinstance(payload, dict):
                raise CarrierFeedError("FMCSA CarrierFeed returned an unexpected response shape")
            return payload
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            detail = ""
            try:
                parsed = json.loads(body)
                raw = parsed.get("detail") if isinstance(parsed, dict) else None
                detail = str(raw)[:200] if raw is not None else ""
            except (ValueError, TypeError):
                pass
            if exc.code in RETRY_CODES and attempt < retries:
                last_error = f"HTTP {exc.code}"
                _time.sleep(RETRY_BASE_DELAY * attempt)
                continue
            if exc.code == 401:
                raise CarrierFeedError(
                    "FMCSA CarrierFeed API key is invalid or inactive (HTTP 401). Leave api_key empty for the "
                    "free preview or check the key in https://fmcsa.listingrail.com/portal"
                ) from None
            if exc.code == 429:
                raise CarrierFeedError("FMCSA CarrierFeed rate limit reached (HTTP 429). Try again later or use a smaller limit") from None
            raise CarrierFeedError(
                f"FMCSA CarrierFeed API error (HTTP {exc.code})" + (f": {detail}" if detail else "")
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = str(getattr(exc, "reason", exc))
            if attempt < retries:
                _time.sleep(RETRY_BASE_DELAY * attempt)
                continue
            raise CarrierFeedError(f"FMCSA CarrierFeed request failed after {retries} attempts: {last_error[:200]}") from None
        except json.JSONDecodeError:
            raise CarrierFeedError("FMCSA CarrierFeed returned a response that is not valid JSON") from None
    raise CarrierFeedError(f"FMCSA CarrierFeed request failed: {last_error[:200]}")


def _build_query(
    api_key: str,
    state: str,
    fleet_tier: str,
    cargo: str,
    authority_class: str,
    days: object,
    search: str,
    min_power_units: object,
    limit: object,
) -> dict:
    key = _clean(api_key)
    tier = "paid_api" if key else "free_preview"
    state_clean = _clean(state).upper()
    if state_clean.lower() == "all":
        state_clean = ""
    if state_clean and (len(state_clean) != 2 or state_clean not in US_STATES):
        raise ValueError("state must be a two-letter US state code such as TX, or empty for all states")
    tier_clean = (_clean(fleet_tier) or "all").lower().replace("-", "_")
    if tier_clean not in FLEET_TIERS:
        raise ValueError("fleet_tier must be one of: " + ", ".join(FLEET_TIERS))
    cargo_clean = _clean(cargo)
    if cargo_clean.lower() == "all":
        cargo_clean = ""
    if len(cargo_clean) > 80:
        raise ValueError("cargo must be 80 characters or fewer")
    authority_clean = (_clean(authority_class) or "all").lower().replace("-", "_")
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
    search_clean = _clean(search)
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
    }


def _api_params(query: dict, *, offset: int = 0, limit: int | None = None) -> dict:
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


def _normalize_row(row: dict, tier: str) -> dict:
    preview = tier == "free_preview"
    raw_cargo = row.get("cargo_types")
    if isinstance(raw_cargo, str):
        cargo = [part.strip() for part in raw_cargo.replace(",", ";").split(";") if part.strip()]
    elif isinstance(raw_cargo, list):
        cargo = [_clean(part) for part in raw_cargo if _clean(part)]
    else:
        cargo = []
    if preview:
        phone = _clean(row.get("phone_masked")) or _clean(row.get("phone"))
        email = _clean(row.get("email_masked")) or _clean(row.get("email_address"))
        officer = _clean(row.get("officer_masked")) or _clean(row.get("company_officer"))
    else:
        phone = _clean(row.get("phone"))
        email = _clean(row.get("email_address"))
        officer = _clean(row.get("company_officer"))
    has_phone = row.get("has_phone") if isinstance(row.get("has_phone"), bool) else bool(phone)
    has_email = row.get("has_email") if isinstance(row.get("has_email"), bool) else bool(email)
    has_officer = row.get("has_officer") if isinstance(row.get("has_officer"), bool) else bool(officer)
    if preview and not has_phone:
        phone = ""
    if preview and not has_email:
        email = ""
    if preview and not has_officer:
        officer = ""
    dot = _clean(row.get("dot_number"))
    power_units = _to_int(row.get("power_units"))
    truck_units = _to_int(row.get("truck_units"))
    total_drivers = _to_int(row.get("total_drivers"))
    return {
        "dot_number": dot,
        "legal_name": _clean(row.get("legal_name")),
        "dba_name": _clean(row.get("dba_name")),
        "status_code": _clean(row.get("status_code")) or "A",
        "operation_class": _clean(row.get("operation_class")),
        "phy_street": _clean(row.get("phy_street")),
        "phy_city": _clean(row.get("phy_city")),
        "phy_state": _clean(row.get("phy_state")).upper(),
        "phy_zip": _clean(row.get("phy_zip")),
        "phone": phone,
        "email_address": email,
        "company_officer": officer,
        "power_units": power_units if power_units is not None else 0,
        "truck_units": truck_units if truck_units is not None else 0,
        "total_drivers": total_drivers if total_drivers is not None else 0,
        "fleet_tier": _clean(row.get("fleet_tier")) or "owner_operator",
        "hm_ind": _clean(row.get("hm_ind")) or "N",
        "cargo_types": cargo,
        "add_date": _clean(row.get("add_date")),
        "mcs150_date": _clean(row.get("mcs150_date")),
        "is_new_authority": row.get("is_new_authority") if isinstance(row.get("is_new_authority"), bool) else True,
        "has_phone": has_phone,
        "has_email": has_email,
        "has_officer": has_officer,
        "contact_masked": preview,
        "data_tier": tier,
        "usdot_url": f"https://fmcsa.listingrail.com/usdot/{dot}" if dot else "",
    }


def _fetch(query: dict, api_key: str, base: str) -> tuple[list[dict], dict]:
    base = _clean(base).rstrip("/") or BASE_URL
    key = _clean(api_key)
    if query["tier"] == "free_preview":
        params = _api_params(query)
        payload = _request_json(f"{base}{PREVIEW_PATH}?{urllib.parse.urlencode(params)}")
        rows = payload.get("carriers")
        if not isinstance(rows, list):
            raise CarrierFeedError("FMCSA CarrierFeed preview response did not include a carriers list")
        return [_normalize_row(row, "free_preview") for row in rows if isinstance(row, dict)], {
            "plan": "",
            "pages": 1,
            "raw_count": len(rows),
        }
    target = query["limit"]
    collected: list[dict] = []
    seen_keys: set[str] = set()
    offset = 0
    pages = 0
    plan = ""
    while len(collected) < target:
        want = min(PAID_PAGE_SIZE, target - len(collected))
        params = _api_params(query, offset=offset, limit=want)
        payload = _request_json(f"{base}{CARRIERS_PATH}?{urllib.parse.urlencode(params)}", headers={"X-API-Key": key})
        rows = payload.get("carriers")
        if not isinstance(rows, list):
            raise CarrierFeedError("FMCSA CarrierFeed carriers response did not include a carriers list")
        plan = _clean(payload.get("plan")) or plan
        pages += 1
        for row in rows:
            if not isinstance(row, dict):
                continue
            normalized = _normalize_row(row, "paid_api")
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


def _dedupe(rows: list[dict], seen: dict, dedupe_days: int) -> tuple[list[dict], dict]:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=dedupe_days)
    kept: dict[str, str] = {}
    for key, raw_ts in seen.items():
        text = _clean(raw_ts)
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            parsed = None
        if parsed is not None and parsed.astimezone(timezone.utc) >= cutoff:
            kept[str(key)] = parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    fresh: list[dict] = []
    stamp = now.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    for row in rows:
        key = row["dot_number"] or f"{row['legal_name']}|{row['add_date']}"
        if key in kept:
            continue
        kept[key] = stamp
        fresh.append(row)
    return fresh, kept


def _digest(rows: list[dict], query: dict, plan: str) -> str:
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
    bits = []
    for key in ("state", "fleet_tier", "cargo", "authority_class", "days", "search", "min_power_units"):
        value = query[key]
        if value not in ("", "all", 0):
            bits.append(f"{key}={value}")
    bits.append(f"limit={query['limit']}")
    lines.append("Query: " + ", ".join(bits))
    if not rows:
        lines.append("No new motor carrier authorities matched this run.")
    for index, row in enumerate(rows[:25], start=1):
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
    if count > 25:
        lines.append(f"... and {count - 25} more rows in the carriers output.")
    lines.append("Powered by FMCSA CarrierFeed: https://fmcsa.listingrail.com/")
    return "\n".join(lines)


def main(
    api_key: str = "",
    state: str = "",
    fleet_tier: str = "all",
    cargo: str = "all",
    authority_class: str = "all",
    days: int = 0,
    search: str = "",
    min_power_units: int = 0,
    limit: int = 25,
    only_new: bool = True,
    seen: dict | None = None,
    dedupe_days: int = 30,
    base_url: str = BASE_URL,
) -> dict:
    query = _build_query(
        api_key=api_key,
        state=state,
        fleet_tier=fleet_tier,
        cargo=cargo,
        authority_class=authority_class,
        days=days,
        search=search,
        min_power_units=min_power_units,
        limit=limit,
    )
    rows, meta = _fetch(query, api_key, base_url)
    if query["min_power_units"] > 0:
        rows = [row for row in rows if int(row.get("power_units") or 0) >= query["min_power_units"]]
    matched = len(rows)
    notes = []
    if query["min_power_units"] > 0:
        notes.append(f"client-side min_power_units >= {query['min_power_units']}")
    if query["tier"] == "free_preview" and query["limit"] >= PREVIEW_MAX_LIMIT:
        notes.append("free preview caps rows at 60 with masked contacts")
    current_seen = seen if isinstance(seen, dict) else {}
    if isinstance(current_seen.get("seen"), dict):
        current_seen = current_seen["seen"]
    if only_new:
        raw_dedupe = 30 if dedupe_days is None or _clean(dedupe_days) == "" else dedupe_days
        if isinstance(raw_dedupe, bool):
            raise ValueError("dedupe_days must be between 1 and 3650")
        try:
            days_int = int(raw_dedupe)
        except (TypeError, ValueError) as exc:
            raise ValueError("dedupe_days must be between 1 and 3650") from exc
        if not 1 <= days_int <= 3650:
            raise ValueError("dedupe_days must be between 1 and 3650")
        rows, updated_seen = _dedupe(rows, current_seen, days_int)
    else:
        updated_seen = current_seen
    digest = _digest(rows, query, meta.get("plan", ""))
    endpoint = f"{_clean(base_url).rstrip('/') or BASE_URL}{PREVIEW_PATH if query['tier'] == 'free_preview' else CARRIERS_PATH}"
    return {
        "tier": query["tier"],
        "plan": meta.get("plan", ""),
        "count": len(rows),
        "matched_before_dedupe": matched,
        "pages": meta.get("pages", 1),
        "endpoint": endpoint,
        "query": query,
        "carriers": rows,
        "digest": digest,
        "filter_notes": notes,
        "seen": updated_seen,
    }
