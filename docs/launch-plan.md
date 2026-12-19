# Launch week: Pretalx Conferences Monitor with n8n, Slack, Google Sheets and an ICS calendar (github)

Date: 2026-12-17

## Day 1

- Engine job publishes `benthepythondev00/pretalx-conferences-scraper-n8n-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, workflow JSON, `action.yml`, runner and examples, and records the asset through `ecosystem_dist.record_asset` and `organic.record_route`.
- Engine job adds repository topics for `n8n`, `n8n-workflow`, `pretalx`, `conferences`, `events`, `event-calendar`, `apify`, `conference-monitor`, `github-actions` and `workflow-automation`.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `pretalx-conferences-scraper-n8n-workflow`.
- Draft for Ben only: one short factual reply in an n8n community or pretalx forum thread where someone asks for pretalx conference monitoring, conference discovery workflows or pretalx calendars, disclosing authorship and linking the repository. No unsolicited posts and no n8n template submission, since Ben skipped n8n template submissions on 2026-10-06.
- Engine job watches Apify Actor runs for `pretalx-conferences-scraper` and refreshes the real-run example and README run date after later successful runs.

## Day 4-7

- Engine job compares the Apify Actor run count for `pretalx-conferences-scraper` with the day 1 baseline (124 total runs, 29 successful runs in the last 30 days, 2 total users, 1 monthly user, last run on 2026-12-17, 0 reviews) to check for referral runs.
- Engine job refreshes `data/actor.json` if Apify pricing or metadata drifts.
- Engine job answers any GitHub issue with setup problems and fixes the workflow JSON, runner or ICS output if a real import error is reported.

## Measure

- GitHub repository views: at least 50 by day 7
- GitHub clones and release downloads: at least 10 by day 7
- New Apify runs for `pretalx-conferences-scraper`: at least 1 attributable to the repository by day 7
- Workflow import or CLI failures reported: 0 unresolved by day 7
