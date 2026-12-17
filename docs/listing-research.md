# Listing research: FMCSA CarrierFeed Workflow (github)

Date: 2026-12-17
Store: github

## Search terms

- `fmcsa github action`: rank before: not found of 0 (GitHub repository search on 2026-12-17 returned 0 repositories)
- `fmcsa workflow`: rank before: not found of 7 (top results include slipperjimmymcgill/fmcsa_playwright, ameer-agent-dev/n8n-freight-fmcsa-detention-engine, dtjohnson83/dot-mcp and ThairuMwangi/zinjaink-b2b-workflows)
- `fmcsa carrier feed`: rank before: not found of 3 (top results are benthepythondev00/fmcsa-carrierfeed, benthepythondev00/us-dot-fmcsa-new-carrier-authority-feed and Hallikhe/fmcsa-trucking-insurance-data)
- `windmill fmcsa`: rank before: not found of 0 (GitHub repository search on 2026-12-17 returned 0 repositories)
- `fmcsa trucking api`: rank before: not found of 16 (top results are yurii1exe/fmcsa-carrier-check, chombadennis/truck-backend, benthepythondev00/us-dot-fmcsa-new-carrier-authority-feed, JUDESTRAHM/fmcsa-carrier-check and Helban/fmcsa-carrier-lead-scraper)
- `new carrier authority`: rank before: not found of 6 (top results are benthepythondev00/us-dot-fmcsa-new-carrier-authority-feed, benthepythondev00/fmcsa-carrierfeed, Shoomaii/fmcsa-carrier-leads-actor and aamirtechs/carrier-onboarding-doctor)

## Rivals

- [FMCSA Trucking Scraper (Apify)](https://apify.com/scrapesage/fmcsa-trucking-scraper): "FMCSA Trucking Scraper - Motor Carriers, Authority & Leads"; $5.00 per 1,000 carrier records; 244 total users, 34 monthly users, no ratings on 2026-12-17; leads with USDOT and MC carrier lookup, officer names, phone, mobile, email, fleet, cargo, authority status, insurance and out-of-service flags with state and registration-date filters.
- [FMCSA New Carrier Feed (Apify)](https://apify.com/curative_blanket/fmcsa-new-carrier-feed): "FMCSA New Carrier Feed - Fresh Trucking Authority Leads"; from $4.00 per 1,000 carrier results; 58 total users, 1 monthly user, 5.00 out of 5 stars with no written review on 2026-12-17; leads with carriers added in the last N days normalized into a clean lead schema for insurance, factoring, brokers and AI lead agents.
- [New Trucking Companies: FMCSA Carrier Leads (Apify)](https://apify.com/transparent_meteorite/fmcsa-new-carrier-leads): "New Trucking Companies: FMCSA Carrier Leads, MC & USDOT"; from $1.68 per 1,000 new carrier records; 29 total users, 2 monthly users, no ratings on 2026-12-17; leads with an FMCSA carrier delta feed, new USDOT and MC numbers, authority registrations, officer names, status, filed email and phone.
- [CarrierOk Pricing](https://www.carrierok.com/pricing): "Carrier Intelligence"; Pro $149/mo, Team $349/mo and Business $499/mo with a 14-day trial that requires a credit card; leads with all 7 BASICs, an ISS score, 50+ risk signals, 500 to 7,500 carrier exports per month, a Chrome extension and an API on higher tiers.
- [ZinjaInk B2B Buying-Trigger Workflows (GitHub)](https://github.com/ThairuMwangi/zinjaink-b2b-workflows): free MIT n8n workflow JSON, MCP endpoints and sample CSV datasets; leads with 440 n8n workflows including an FMCSA trucking fleet daily sync that calls a ZinjaInk Apify actor with an Apify token.
- [Shoomaii/fmcsa-carrier-leads-actor (GitHub)](https://github.com/Shoomaii/fmcsa-carrier-leads-actor): free repository with an Apify Actor, MCP server and Cloudflare Worker lookup; recommends $0.005 per lead on Apify and a $49/mo managed daily digest, and requires an Apify or Cloudflare deployment.

## Applied

- Title: `FMCSA CarrierFeed: New Motor Carrier Authority Feed` (51 characters, within GitHub Marketplace's 100-character limit)
- Repository: `benthepythondev00/fmcsa-carrierfeed-workflow` with tag `v1.0.0`, used as `uses: benthepythondev00/fmcsa-carrierfeed-workflow@v1.0.0`
- Headline: `FMCSA CarrierFeed Workflow: GitHub Action and Windmill script for new motor carrier authorities`
- Description: Leads with what the workflow returns (newly authorized US DOT motor carriers from the official FMCSA Company Census dataset `az4n-8mr2` normalized every 12 hours, 6,895 active carriers across 51 states and DC, 364 added in 24 hours and 2,492 in 7 days at the 2026-12-17 snapshot), both run paths (composite GitHub Action and Windmill Python script), keyless free preview with up to 60 masked rows, paid unmasked API rows up to 5,000 per Action run, 30-day USDOT dedupe, filters for state, fleet tier, cargo, authority class, recency, keyword and minimum power units, JSON and CSV files and a digest. Answers buyer questions about cost, masking, dedupe, filters and differences from CarrierOk and Apify actors.
- Why: Apify FMCSA actors charge $1.68 to $6.00 per 1,000 records or more, ship no GitHub Action or Windmill script, and keep no local dedupe state. CarrierOk is a $149 to $499/mo per-seat platform with a card-required trial and export caps. MotorCarrierData sells a $95 monthly Excel batch and PollyAI starts at $39/mo per state according to the FMCSA comparison page. ZinjaInk publishes n8n JSON but needs an Apify token and an Apify actor. This repository gives GitHub Actions and Windmill users a tested MIT workflow around FMCSA CarrierFeed with a keyless preview and a clear attribution link.

## Feature baseline

- New motor carrier rows with USDOT, legal name, location, fleet, cargo and add date: baseline (6 of 6 rivals return carrier identity, fleet and cargo fields; ZinjaInk returns them through its Apify actor); ours: yes, tested by `test_normalize_preview_row_masks_contacts`, `test_normalize_paid_row_unmasked` and the five rows in `examples/real-run.json`
- State, fleet, cargo or authority filters: baseline (5 of 6 rivals; all three Apify actors and Shoomaii expose state and fleet or cargo filters, while ZinjaInk defers to an Apify actor); ours: yes, tested by `test_build_query_validation`, `test_preview_fetch_passes_filters_and_omits_key` and `test_paid_fetch_paginates_and_sends_header`
- JSON output: baseline (6 of 6 rivals); ours: yes, tested by `test_cli_dry_run_and_live_paths` and `examples/real-run.json`
- CSV or spreadsheet export: baseline (5 of 6 rivals; the Apify actors write datasets, CarrierOk exports CSV, ZinjaInk ships sample CSV files and Shoomaii exports rows; MotorCarrierData sells Excel); ours: yes, tested by `test_csv_columns_and_escaping` and `examples/real-run.csv`
- Scheduled or recurring monitoring: baseline (5 of 6 rivals; Apify schedules, CarrierOk monitoring, ZinjaInk n8n schedules and Shoomaii daily digest); ours: yes, tested by `test_only_new_dedupe_and_state_prune` and the cron example in README
- Unmasked contact details on paid rows: baseline (6 of 6 rivals; all three Apify actors, CarrierOk, ZinjaInk and Shoomaii return phone, email or officer data on paid paths); ours: yes, tested by `test_normalize_paid_row_unmasked` against the paid API response shape
- Keyless free preview with masked contacts: differentiator (Apify actors need Apify credit, CarrierOk needs a card trial, ZinjaInk needs an Apify token and Shoomaii needs an Apify or Cloudflare deploy); ours: yes, tested by the live free-preview rows in `examples/real-run.json`
- 30-day USDOT dedupe in a JSON state file: differentiator (0 of 6 rivals expose a local 30-day USDOT state file; Shoomaii tracks delivered leads inside its paid actor and CarrierOk monitors server-side); ours: yes, tested by `test_only_new_dedupe_and_state_prune`
- GitHub Action plus Windmill script in one MIT package: differentiator (0 of 6 rivals; ZinjaInk ships n8n JSON only and Shoomaii ships an Apify Actor and Worker); ours: yes, tested by `test_action_metadata_matches_runner` and `test_windmill_script_free_and_paid`
- Plain-text digest ready for Slack or email: differentiator (2 of 6 rivals: Shoomaii daily digest and ZinjaInk n8n steps; the others return datasets or UI); ours: yes, tested by `test_digest_caps_rows_and_formats_contacts`
- Minimum power units filter: baseline (2 of 6 rivals: Shoomaii exposes `minPowerUnits` and `maxPowerUnits`, Apify actors expose fleet filters); ours: yes, tested by `test_min_power_units_filter`
- Apify dataset output and Apify scheduling UI: differentiator (4 of 6 rivals are Apify Actors or call one); ours: no (writes local JSON and CSV files; GitHub Actions and Windmill provide scheduling)

## AI search (GEO/AEO)

- "Is there a GitHub Action for FMCSA new motor carrier authority leads?": answered by the README FAQ "Is there a GitHub Action for FMCSA new motor carrier authority leads?" and `action.yml`
- "How do I get newly authorized US carriers without an API key?": answered by the README FAQ "How do I get newly authorized US carriers without an API key?" and `examples/real-run.json`
- "Does the FMCSA CarrierFeed free preview include phone and email?": answered by the README FAQ "Does the free preview include phone and email?" and the preview row fields in `data/service.json`
- "How much does FMCSA CarrierFeed cost?": answered by the README "Free preview and paid API" table and `data/service.json` plans
- "How do I stop duplicate carrier alerts across daily runs?": answered by the README FAQ "How do I stop duplicate carrier alerts across daily runs?" and the `only_new` input row
- "Can I run a daily FMCSA new authority monitor in Windmill?": answered by the README "Quick start in Windmill" section and `windmill/fmcsa_new_authorities.py`

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
