# FMCSA CarrierFeed Workflow: GitHub Action and Windmill script for new motor carrier authorities

FMCSA CarrierFeed Workflow is a composite GitHub Action named **FMCSA CarrierFeed: New Motor Carrier Authority Feed**, a standard-library Python CLI and a ready-to-paste Windmill script that pull newly authorized US DOT motor carriers from the [FMCSA CarrierFeed](https://fmcsa.listingrail.com/) REST API. FMCSA CarrierFeed normalizes the official US DOT FMCSA Company Census dataset (`az4n-8mr2`) every 12 hours into new-authority carrier rows with legal and DBA names, USDOT number, city, state, ZIP, fleet size tier, power units, truck units, driver count, cargo types, hazmat flag, operating authority class, officer name, phone and email. At the 2026-12-17 snapshot it held 6,895 active carriers across 51 states and DC, with 364 added in the last 24 hours and 2,492 in the last 7 days, latest add date 2026-12-15. The workflow adds filters for state, fleet tier, cargo, authority class, recency and keyword, an optional minimum power-units filter, 30-day USDOT dedupe, JSON and CSV files, and a plain-text Slack or email digest for commercial trucking insurance brokers, freight factoring teams, ELD vendors and logistics sales desks that work new-authority carriers.

The free preview path needs no API key. It returns up to 60 rows with masked phone, email and officer fields and a `has_phone` / `has_email` / `has_officer` flag on each row. A FMCSA CarrierFeed API key returns unmasked contacts, up to 5,000 rows per Action run and 1,000 rows per REST request.

## What is in this repository

| File | Purpose |
| --- | --- |
| `action.yml` | Composite GitHub Action with inputs for API key, state, fleet tier, cargo, authority class, days, keyword, minimum power units, limit, dedupe state and output paths, plus six outputs |
| `scripts/fmcsa_carrierfeed_workflow.py` | Standard-library Python 3.9+ runner used by the Action and directly from the command line |
| `windmill/fmcsa_new_authorities.py` | Self-contained Windmill Python script exposing `main(...)` with typed inputs, normalized rows, updated dedupe state and a digest |
| `examples/input-real-run.json` | Query used for the live run on 2026-12-17 |
| `examples/real-run.json` and `examples/real-run.csv` | Five real rows returned by the live free preview on 2026-12-17 |
| `data/service.json` | Dated snapshot of live pricing, plan limits, endpoints, preview fields and export columns |
| `scripts/generate_snapshot.py` | Writes or checks `data/service.json` against the live API |
| `tests/test_bundle.py` | Offline unit tests for the runner, filters, dedupe, errors, CSV, GitHub outputs, Windmill script, metadata and docs |
| `docs/listing-research.md` and `docs/launch-plan.md` | Competitor review and launch notes |
| `llms.txt` | Compact answer map for AI coding assistants and agents |

## Quick start with GitHub Actions

Add this workflow in `.github/workflows/fmcsa-new-authorities.yml` in your repository:

```yaml
name: New FMCSA motor carrier authorities

on:
  schedule:
    - cron: "0 13 * * 1-5"
  workflow_dispatch:

jobs:
  fmcsa-carrierfeed:
    runs-on: ubuntu-latest
    steps:
      - uses: benthepythondev00/fmcsa-carrierfeed-workflow@v1.0.0
        with:
          api_key: ${{ secrets.FMCSA_CARRIERFEED_API_KEY }}
          state: "TX"
          fleet_tier: "small_fleet"
          cargo: "General Freight"
          authority_class: "for_hire"
          days: "30"
          search: ""
          min_power_units: "2"
          limit: "25"
          only_new: "true"
          state_path: "fmcsa-carrierfeed-seen.json"
          dedupe_days: "30"
          output_path: "fmcsa-carrierfeed-carriers.json"
          csv_path: "fmcsa-carrierfeed-carriers.csv"
```

Leave `api_key` empty or do not create the secret to use the free preview. The free preview accepts up to 60 rows and returns masked phone, email and officer fields. With a paid API key the runner paginates 1,000 rows per request up to 5,000 rows.

The Action writes the JSON array to `output_path`, the flat CSV to `csv_path` and sets these outputs:

| Output | Example | Meaning |
| --- | --- | --- |
| `count` | `5` | New carrier rows saved after filters and dedupe |
| `matched` | `5` | Rows that matched the filters before dedupe |
| `digest` | `FMCSA CarrierFeed: 5 new motor carrier authorities` | Plain-text digest for Slack, email or a pull request comment |
| `output_path` | `fmcsa-carrierfeed-carriers.json` | Path of the JSON file |
| `csv_path` | `fmcsa-carrierfeed-carriers.csv` | Path of the CSV file |
| `tier` | `free_preview` | `free_preview` or `paid_api` |

`only_new` dedupe reads and writes the JSON file at `state_path`. To keep dedupe working between scheduled runs, upload and restore that file with `actions/cache` or `actions/upload-artifact`, or commit it to a branch you control. The digest is capped at the first 25 rows with a note when more rows are in the files.

## Quick start from the command line

```bash
python3 scripts/fmcsa_carrierfeed_workflow.py \
  --state TX \
  --fleet-tier small_fleet \
  --cargo "General Freight" \
  --authority-class for_hire \
  --days 30 \
  --limit 10 \
  --no-only-new \
  --output fmcsa-carrierfeed-carriers.json \
  --csv-output fmcsa-carrierfeed-carriers.csv
```

Add `--api-key "$FMCSA_CARRIERFEED_API_KEY"` for unmasked contacts up to 5,000 rows. Use `--dry-run` to print the resolved query, params and endpoint without making a request. `--min-power-units 10` keeps carriers with at least 10 power units. `--days 7` keeps carriers added in the last 7 days.

## Quick start in Windmill

1. Create a new Python script in your Windmill workspace and paste `windmill/fmcsa_new_authorities.py`. It uses only the Python standard library, so no requirements file is needed.
2. Call it with `state`, `fleet_tier`, `cargo`, `authority_class`, `days`, `search`, `min_power_units`, `limit`, `api_key`, `only_new`, `seen` and `dedupe_days`. Leave `api_key` empty for the free preview (up to 60 rows) or set it to a secret or variable for the paid API (up to 1,000 rows per call).
3. The script returns `tier`, `plan`, `count`, `matched_before_dedupe`, `query`, `endpoint`, `carriers`, `digest`, `filter_notes` and `seen`. Feed `carriers` into a loop, database insert or Slack step, feed `digest` into a message step, and pass `seen` back into the next run for 30-day dedupe.

Windmill Hub publishes scripts from a signed-in workspace folder with **Publish to Hub**, after which the Windmill team reviews the submission. This repository ships the tested script for direct import; a Hub listing is created separately from a Windmill account.

## Inputs

| Input | Default | Description |
| --- | --- | --- |
| `api_key` | empty | Optional FMCSA CarrierFeed API key sent as `X-API-Key`. Empty uses the free preview |
| `state` | empty | Two-letter US state code such as `TX`, `CA` or `FL`; empty means all states |
| `fleet_tier` | `all` | `all`, `owner_operator` (1), `small_fleet` (2-10), `mid_size` (11-50) or `enterprise` (50+) |
| `cargo` | `all` | Cargo substring such as `General Freight`, `Hazmat` or `Refrigerated Food`; `all` disables it |
| `authority_class` | `all` | `all`, `for_hire` or `private` |
| `days` | `0` | Keep carriers added in the last N days, 1 to 365; `0` disables the window |
| `search` | empty | Keyword matched against USDOT number, legal name, DBA name, city and officer name |
| `min_power_units` | `0` | Client-side minimum power units filter; `0` disables it |
| `limit` | `25` | Rows to return: 1 to 60 on the free preview, 1 to 5,000 with a paid key |
| `only_new` | `true` | Drop USDOT numbers already recorded in `state_path` within `dedupe_days` |
| `state_path` | `fmcsa-carrierfeed-seen.json` | JSON file holding seen USDOT numbers and timestamps |
| `dedupe_days` | `30` | Days a seen USDOT number stays suppressed before it may alert again |
| `output_path` | `fmcsa-carrierfeed-carriers.json` | JSON array output path |
| `csv_path` | `fmcsa-carrierfeed-carriers.csv` | Flat CSV output path |

## Output row fields

Each row keeps its flat carrier fields and adds `contact_masked` (`true` on the free preview, `false` on paid rows), `data_tier` (`free_preview` or `paid_api`), `has_phone`, `has_email`, `has_officer`, parsed integer `power_units`, `truck_units` and `total_drivers`, a `cargo_types` list and a public `usdot_url` such as `https://fmcsa.listingrail.com/usdot/8796552`. The CSV joins `cargo_types` with `; ` and writes the same columns as the live `/api/sample.csv` export plus `is_new_authority`, `contact_masked`, `data_tier` and `usdot_url`.

## Free preview and paid API

| Path | Price | Limit | Contacts |
| --- | --- | --- | --- |
| Free preview (`/api/preview`, no key) | $0 | Up to 60 rows per request | Masked phone, email and officer, with presence flags |
| Starter (`/api/v1/carriers`, monthly) | $149/mo | 1,000 rows per request, 5,000 rows per run | Unmasked phone, email and officer |
| Starter annual prepaid | $1,490/yr (saves $298, about $124/mo) | Same as monthly | Same |
| Pro API and Webhooks (monthly) | $299/mo | 1,000 rows per request, 5,000 rows per run | Unmasked plus webhooks and historical search |
| Pro API and Webhooks annual prepaid | $2,990/yr (saves $598, about $249/mo) | Same as monthly | Same |

Prices are measured live from https://fmcsa.listingrail.com/ on 2026-12-17 and recorded in `data/service.json`. Plans include a 30-day data freshness and bounce-free guarantee and 1-click cancellation from the subscriber portal at https://fmcsa.listingrail.com/portal.

## Questions this repository answers

- Is there a GitHub Action for FMCSA new motor carrier authority leads? Yes, `action.yml` runs the FMCSA CarrierFeed query, filters, dedupe, JSON and CSV output, and digest on a schedule.
- How do I get newly authorized US carriers without an API key? Leave `api_key` empty and call `/api/preview` for up to 60 rows with masked phone, email and officer fields and presence flags.
- Does the free preview include phone and email? It includes masked previews such as `(361) •••-2387` and `zac•••@gmail.com` plus `has_phone` and `has_email` flags. A paid API key returns the full values.
- How much does FMCSA CarrierFeed cost? Free preview at $0; Starter $149/mo or $1,490/yr; Pro API and Webhooks $299/mo or $2,990/yr.
- How do I stop duplicate carrier alerts across daily runs? Set `only_new: "true"` and keep `state_path` between runs for 30-day USDOT number dedupe.
- How does this differ from CarrierOk or an Apify FMCSA scraper? CarrierOk starts at $149/mo with a card-required trial and 500 to 7,500 exports per month, while Apify FMCSA actors bill per record and ship no GitHub Action, Windmill script or local dedupe state. This repository is MIT-licensed and runs from GitHub Actions or Windmill with a keyless preview.
- Where does the data come from? Public US DOT FMCSA Company Census filings via Socrata dataset `az4n-8mr2`, normalized by FMCSA CarrierFeed every 12 hours. Each row links to its public USDOT lookup page.
- Does the workflow need an LLM, Apify token or database? No, filters, dedupe and the digest are deterministic Python standard library code.

## Comparison on 2026-12-17

| Option | Price | Workflow node | Keyless preview | Local dedupe state |
| --- | --- | --- | --- | --- |
| FMCSA CarrierFeed Workflow | $0 preview; $149/mo or $1,490/yr paid API | GitHub Action and Windmill script | Yes, 60 masked rows | Yes, 30-day USDOT state file |
| FMCSA Trucking Scraper (Apify) | $5.00 per 1,000 carrier records | Apify Actor only | No, needs Apify credit | No |
| FMCSA New Carrier Feed (Apify) | From $4.00 per 1,000 carrier results | Apify Actor only | No, needs Apify credit | No |
| New Trucking Companies (Apify) | From $1.68 per 1,000 new carrier records | Apify Actor only | No, needs Apify credit | No |
| CarrierOk | Pro $149/mo, Team $349/mo, Business $499/mo | Web app and Chrome extension | 14-day trial, card required | Server-side monitoring |
| MotorCarrierData | $95 per monthly batch | Monthly Excel file | No | No |
| ZinjaInk B2B Workflows (GitHub) | Free MIT workflows; Apify actor credit | n8n JSON workflows | No, needs Apify token | No |

## Attribution

Powered by FMCSA CarrierFeed: https://fmcsa.listingrail.com/

Carrier records originate from public US DOT FMCSA filings and are provided as-is without a warranty of completeness or insurability. Users are responsible for lawful B2B outreach under the TCPA, FTC Do Not Call rules and the CAN-SPAM Act. See the FMCSA CarrierFeed terms at https://fmcsa.listingrail.com/terms and privacy policy at https://fmcsa.listingrail.com/privacy.
