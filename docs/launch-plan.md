# Launch week: FMCSA CarrierFeed Workflow (github)

Date: 2026-12-17

## Day 1

- Engine job publishes `benthepythondev00/fmcsa-carrierfeed-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, `action.yml`, runner, Windmill script and examples, and records the asset in `ecosystem_dist` with status `live`.
- Engine job sets repository topics `github-actions`, `workflow-automation`, `windmill`, `fmcsa`, `usdot`, `trucking`, `motor-carrier`, `carrier-authority`, `b2b-leads`, `data-feeds` and `python`.
- Engine job verifies the GitHub Actions CI run for the release commit passes, then checks GitHub Marketplace qualification through the engine's directory pipeline. Publishing the Marketplace listing needs the owner's GitHub Marketplace Developer Agreement acceptance and 2FA release click, so the engine proposes that as its own step instead of doing it here.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `fmcsa-carrierfeed-workflow`.
- Engine job runs `scripts/generate_snapshot.py --check` against the live FMCSA CarrierFeed API and refreshes `data/service.json` if plan prices, plan limits, endpoints or preview fields drift.
- Draft for Ben only: one short factual note in a developer forum or community thread where someone asks how to monitor new FMCSA carrier authorities in GitHub Actions or Windmill, disclosing authorship and linking `https://github.com/benthepythondev00/fmcsa-carrierfeed-workflow`. No unsolicited posts, no mass outreach and no fake reviews.
- Engine job checks whether FMCSA CarrierFeed's `/llms.txt` or MCP pages should link the workflow repository; if the FMCSA CarrierFeed app repo is outside this job's worktree, open a follow-up proposal instead.

## Day 4-7

- Engine job reads GitHub repository views, clones and release downloads again and checks new issues for setup or API problems.
- Engine job runs `scripts/generate_snapshot.py --check` and refreshes `data/service.json` if the live contract changed.
- Engine job checks GitHub search for `fmcsa workflow`, `fmcsa carrier feed`, `fmcsa trucking api` and `new carrier authority` and records the rank in `docs/listing-research.md`.
- Engine job checks FMCSA CarrierFeed funnel or server logs for referral visits with `utm_source=github` or the repository URL, if the engine holds the log access.
- Engine job checks whether the Windmill script fits a Windmill Hub submission once a Windmill account is connected; a Hub submission is separate from this repository and needs a signed-in workspace.

## Measure

- GitHub repository views: at least 40 by day 7
- GitHub clones and release downloads: at least 8 by day 7
- Action runs or Windmill imports reported in issues: 0 unresolved setup failures by day 7
- GitHub search presence for `fmcsa workflow` and `fmcsa carrier feed`: repository indexed by day 7
- FMCSA CarrierFeed referral visits or new checkout starts attributed to the repository: at least 1 by day 30
