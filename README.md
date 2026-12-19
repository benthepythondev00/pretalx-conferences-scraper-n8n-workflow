# Pretalx Conferences Monitor with n8n, Slack, Google Sheets and an ICS calendar

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [Pretalx Conferences Scraper](https://apify.com/benthepythondev/pretalx-conferences-scraper) Apify Actor, keep public pretalx.com conferences inside a date window, filter by keyword and timezone, skip event slugs already delivered in the last 365 days, and send a sorted digest to Slack with optional Google Sheets rows and an ICS calendar file. It is built for DevRel and community teams, event marketers, sponsorship and partnerships teams, conference researchers and open-source projects that track public pretalx conferences.

The workflow runs with an Apify API token and n8n workflow static data. It needs no pretalx login, pretalx API token, database, LLM key or separate scraping code. The Actor reads the public event list at `https://pretalx.com/api/events/`, which answered HTTP 200 anonymously on 17 December 2026 and returned 767 events.

## What is in this repository

- `workflows/pretalx-conferences-monitor.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, a daily schedule, keyword and timezone filters, the date window, 365-day slug dedupe, normalized conference fields, a Slack digest and Google Sheets append.
- `action.yml` and `scripts/run_pretalx_conferences.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, keep an optional JSON state file, write a JSON array of conference rows, a plain-text digest and an ICS calendar.
- `examples/real-run.json`: three real event rows from the live Actor run on 17 December 2026 with input `{"maxResults": 3}`: `TechSummit 2027 in Berlin` (slug `techsummit-2027-berlin`, 2027-10-27, Europe/Berlin), `VHB-TIE 2027` (slug `vhb-tie-2027`, 2027-09-22 to 2027-09-24, Europe/Berlin) and `Rural History 2027` (slug `upfhs`, 2027-09-07 to 2027-09-10, UTC).
- `examples/input-real-run.json`: the input used for the live run.
- `data/actor.json`: snapshot of the public Apify Store metadata and pricing events.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the ICS output and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never put a token in the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/pretalx-conferences-monitor.json`.
3. Open **Set watch settings** and edit the values. The defaults request `maxResults` 100 from the Actor, keep conferences inside the next `daysAhead` 180 days, leave `keywords` and `timezone` empty, set `includePast` false, set `onlyNew` true and leave the Slack webhook placeholder to replace.
4. Select your Header Auth credential on **Run Pretalx Conferences Scraper**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
6. Click **Execute workflow** once to confirm rows, then activate **Daily schedule**.

If the Actor returns no rows, or no row passes the date window, keyword, timezone or 365-day dedupe filters, the Code node returns no items and the Slack and Sheets nodes are skipped.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `maxResults` | `100` | Sent to the Actor as `maxResults` (1 to 1000). The public pretalx event list is ordered by start date descending, so raise it when you need events that sit deeper in the list. On 17 December 2026, `100` returned 73 of the 75 events that had not ended, and `160` returned all 75. |
| `daysAhead` | `180` | Keeps conferences whose `date_from` is within this many days from today (1 to 3650). Rows that already ended are dropped unless `includePast` is true. |
| `keywords` | empty | Comma-separated terms matched case-insensitively against the event title or slug. Any term matching keeps the row. Leave empty for all conferences. |
| `timezone` | empty | Optional exact IANA timezone filter such as `Europe/Berlin`. Matching ignores letter case. Leave empty for all timezones. |
| `includePast` | `false` | When true, keeps conferences whose `date_to` is before today inside the rows the Actor returned. It cannot bring back events the Actor did not return because of `maxResults`. |
| `onlyNew` | `true` | Skips event slugs delivered in the last 365 days using n8n workflow static data. Set to false to report every matching conference on each run. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The workflow sends only `maxResults` to the Actor input schema. `daysAhead`, `keywords`, `timezone`, `includePast` and `onlyNew` are applied in the Code node after the Actor returns rows.

## Output fields

Each matching conference becomes one row with these fields:

| Field | Example |
|---|---|
| `event_slug` | `techsummit-2027-berlin` |
| `event_title` | `TechSummit 2027 in Berlin` |
| `event_url` | `https://pretalx.com/techsummit-2027-berlin/` |
| `date_from` | `2027-10-27` |
| `date_to` | `2027-10-27` |
| `timezone` | `Europe/Berlin` |
| `is_public` | `true` |
| `days_until` | `314` (days from the UTC run date to `date_from`, negative when the event already started) |
| `duration_days` | `1` (inclusive days from `date_from` to `date_to`) |
| `status` | `upcoming`, `ongoing` or `past` |
| `source` | `pretalx Conference API` |
| `scraped_at` | `2026-12-17T07:57:37.034876+00:00` |

The Slack digest lists matching conferences sorted by start date with dates, timezone and event link. Google Sheets receives one flattened row per conference.

## Dedupe and filter cost

The seen event slugs live in n8n workflow static data for 365 days, so no database is needed. Older slugs expire and may alert again after a full year. The GitHub Action and CLI keep the same state in a JSON file when `--state-file` or `state_file` is set.

The Actor saves rows before the workflow sees them. Date window, keyword, timezone and dedupe filters therefore run after Apify has billed the saved rows, so a scheduled run still pays for every row the Actor returns up to `maxResults`. Keep `maxResults` as small as your window allows.

## ICS calendar output

The runner and GitHub Action can write an ICS calendar alongside the JSON rows. Pass `--ics pretalx-conferences.ics` to the CLI or set `ics_path` on the Action. Every conference becomes an all-day `VEVENT` with `UID` `<slug>@pretalx.com`, `DTSTART;VALUE=DATE`, an exclusive `DTEND;VALUE=DATE` one day after `date_to`, `SUMMARY`, `URL` and a `DESCRIPTION` that names the timezone and the Actor link. Subscribe to or import the file in any calendar client that supports ICS.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: Pretalx conferences monitor

on:
  schedule:
    - cron: "0 8 * * 1"
  workflow_dispatch:

jobs:
  pretalx-conferences:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: benthepythondev00/pretalx-conferences-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          max_results: "100"
          days_ahead: "180"
          keywords: ""
          timezone: ""
          include_past: "false"
          state_file: pretalx-conferences-state.json
          output_path: pretalx-conferences.json
          ics_path: pretalx-conferences.ics
      - name: Save the conference state
        run: |
          git config user.name github-actions
          git config user.email github-actions@users.noreply.github.com
          git add pretalx-conferences-state.json
          git commit -m "chore: update Pretalx conference state" || true
          git push
```

The Action writes the JSON array to `output_path`, writes the ICS calendar to `ics_path`, updates `state_file` with the delivered slugs and exposes four outputs: `count`, `digest`, `output_path` and `ics_path`. Use the digest in a Slack or email step.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_pretalx_conferences.py \
  --max-results 100 \
  --days-ahead 180 \
  --keywords "python, django" \
  --state-file pretalx-conferences-state.json \
  --output pretalx-conferences.json \
  --ics pretalx-conferences.ics
```

Add `--timezone Europe/Berlin` to narrow by timezone, `--include-past` to keep ended rows, and `--dry-run` to print the Actor input without making a request.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing. Every run charges a start event plus the per-result event for each conference the Actor saves to its dataset.

As of 17 December 2026, the Apify Store page listed the Actor from `$2.00 per 1,000 results`, and the Free plan event prices were `$0.00005` per run start and `$0.0025` per saved event (about `$2.50` per 1,000 events plus the start event). Higher Apify plans carry lower per-result event prices: Bronze `$0.00225`, Silver `$0.002125`, Gold `$0.002`. A run returning 100 events therefore costs about `$0.25` plus the start event and platform usage. Check the [Actor page](https://apify.com/benthepythondev/pretalx-conferences-scraper) for current rates before your first paid run.

Filtering and deduplication run after the Actor returns rows, so a weekly monitor with `maxResults` 100 pays for up to 100 saved events per run even when many rows are skipped.

## Data source and attribution

The Actor reads the public pretalx event API at `https://pretalx.com/api/events/`. Public conference metadata only is requested: event name, slug, start and end dates, timezone and public status. The API docs are at [docs.pretalx.org/api/fundamentals](https://docs.pretalx.org/api/fundamentals), which notes that authenticated requests are rate limited to 360 requests per minute per user.

The pretalx software is licensed under AGPL-3.0 and the API documentation is published under CC BY-SA 4.0. The pretalx.com `robots.txt` disallows `/api/` for generic crawlers. This repository wraps the already-listed Apify Actor and adds no new scraping code; check pretalx terms and your own use case before scheduling runs. Preserve the returned `event_url`, `event_slug` and `source` fields when you publish or share rows. This repository is an independent automation package and is not affiliated with or endorsed by pretalx.

## Compared with other n8n and Apify options

| Option | What it offers | How this repository differs |
|---|---|---|
| [Conference Agenda & Speaker Scraper](https://apify.com/springlike_meadowland/conference-agenda-scraper) | Turns 1 to 10 public Pretalx schedule URLs into session and speaker rows; from `$1.00` per 1,000 saved sessions; 2 total users, 1 monthly user; no ratings. | Session-level and limited to event URLs you already have. Ours covers the event-level public pretalx.com directory across all listed conferences with date window, keyword and timezone filters, 365-day slug dedupe, Slack digest, Google Sheets rows and an ICS calendar. |
| [10times Events Scraper](https://apify.com/zen-studio/10times-events-scraper) | Trade show and conference data from 10times.com with 59 data points per event; from `$2.79` per 1,000 events; 519 total users, 86 monthly users; no ratings. | Covers 10times.com, not pretalx.com, and ships no n8n workflow or GitHub Action. Ours focuses on public pretalx events and automation delivery. |
| [Conference Speakers Scraper](https://apify.com/amygraphics/conference-speakers-scraper) | Speaker discovery from supported conference pages, WikiCFP, Sessionize and search keywords; from `$1.50` per 1,000 speakers; 5 total users, 5 monthly users; no ratings. | Speaker-level with its own monitor state that is not exactly-once and is limited to 20,000 IDs. Ours is event-level, needs no LLM key, and ships deterministic filters plus n8n, Action and ICS output. |
| [Google Events API](https://apify.com/johnvc/google-events-api---access-google-events-data) | Google Events search results for concerts, conferences, festivals and sports; from `$0.01` per 1,000 results plus a setup event; 395 total users, 56 monthly users; 5.0 stars from 4 ratings, no written reviews. | Google Events, not pretalx.com, and ships no workflow package. Ours uses the pretalx event API and delivers Slack, Sheets and ICS output. |
| [n8n template 6728](https://n8n.io/workflows/6728) and [6568](https://n8n.io/workflows/6568) | Weekly Eventbrite discovery with ScrapeGraphAI speaker and agenda analysis; free templates; both require a self-hosted n8n instance and a ScrapeGraphAI API key; last update 10 months ago. | No LLM or ScrapeGraphAI key, no self-hosted requirement, pretalx.com as the source, deterministic filters and Slack, Sheets plus ICS output. |

## FAQ

**How do I monitor new Pretalx conferences in n8n?** Import `workflows/pretalx-conferences-monitor.json`, add an Apify token in a Header Auth credential, set your `daysAhead`, `keywords` and `timezone` in **Set watch settings**, and activate **Daily schedule**. The workflow keeps unseen event slugs for 365 days and sends matching conferences to Slack, Google Sheets or both.

**Is there an n8n workflow for pretalx conference discovery?** Yes. This repository ships an importable n8n workflow and a GitHub Action that call the Pretalx Conferences Scraper Actor and filter the public pretalx.com event list by date window, keyword and timezone. No pretalx workflow was found in the n8n template gallery or on GitHub on 17 December 2026.

**Can I filter Pretalx conferences by date window, keyword or timezone?** Yes. `daysAhead` keeps events starting within the next N days, `keywords` matches the event title or slug and `timezone` keeps one exact IANA zone such as `Europe/Berlin`. All three run in the Code node and in the runner CLI.

**Can I export upcoming Pretalx conferences to an ICS calendar or Google Sheets?** Yes. The workflow appends one row per conference to Google Sheets, and the GitHub Action or CLI writes an ICS calendar with an all-day VEVENT per conference plus the JSON rows.

**Can I run the Pretalx conferences monitor from GitHub Actions?** Yes. The composite Action in `action.yml` wraps the standard-library runner, takes the same window, keyword and timezone settings, writes the JSON rows and ICS calendar, and exposes `count`, `digest`, `output_path` and `ics_path` outputs.

**How much does the Pretalx Conferences Scraper cost per run?** The workflow and Action code are free. Apify bills pay-per-event pricing: on 17 December 2026 the Free plan prices were `$0.00005` per run start and `$0.0025` per saved event, and the Store page listed the Actor from `$2.00` per 1,000 results. Filters and dedupe run after the Actor saves rows, so keep `maxResults` small.

**Does the Pretalx Conferences Scraper need a pretalx login or API key?** No. The Actor reads the public pretalx event list without a pretalx account, token or cookie. You need an Apify API token to run the Actor.

**Why did my run return no rows?** The window may contain no new conferences, the keyword or timezone filter may be too narrow, or every matching slug may already be in the last 365 days of state. Check the Actor log, widen one filter at a time, and set `onlyNew` false or point at a fresh state file to see all matching rows.
