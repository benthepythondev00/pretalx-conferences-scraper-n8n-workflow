# Listing research: Pretalx Conferences Monitor with n8n, Slack, Google Sheets and an ICS calendar (github)

Date: 2026-12-17
Store: github

## Search terms

- `pretalx n8n`: rank before: not found of 0 (GitHub repository search `pretalx n8n` 2026-12-17; n8n template search `pretalx` returned `totalWorkflows: 2`, both unrelated pre-call brief templates)
- `pretalx calendar`: rank before: not found of 1 (GitHub repository search 2026-12-17; the only result is bot2904/pretalxCalendarExporter, which exports a logged-in user's starred sessions to ICS)
- `pretalx scraper`: rank before: not found of 0 (GitHub repository search 2026-12-17)
- `conference n8n`: rank before: not found of 15 (GitHub repository search 2026-12-17; n8n template search `conference` returned `totalWorkflows: 6`, none a pretalx or public event-directory monitor)
- `apify n8n workflow`: rank before: not found of 419 (GitHub repository search 2026-12-17)
- `pretalx` in Apify Store: our Actor `benthepythondev/pretalx-conferences-scraper` rank before: #1 of 2 (Apify Store API search 2026-12-17); `conference`: #51 of 100, `conference agenda`: #73 of 100, `conference scraper`: #49 of 100 (total capped at 100)

## Rivals

- [Conference Agenda & Speaker Scraper](https://apify.com/springlike_meadowland/conference-agenda-scraper): "Turn public Pretalx schedules into structured session and speaker lists for event research and sponsor planning"; from $1.00 per 1,000 saved sessions; 2 total users, 1 monthly user, no ratings; leads with 1 to 10 public Pretalx schedule URLs returning session title, speakers, time, room, track and schedule link. Its page states: "It does not collect arbitrary conference websites, generic Frab instances without a verified export, attendee lists, private APIs, or speaker email/contact details."
- [10times Events Scraper](https://apify.com/zen-studio/10times-events-scraper): "Extract trade shows, conferences, and exhibitions from 10times.com with 59 data points per event"; from $2.79 per 1,000 events; 519 total users, 86 monthly users, no ratings; leads with city, industry, date and keyword filters, organizer contacts, venue details and visitor estimates. Its FAQ says: "Not up front, no count is published."
- [Conference Speakers Scraper](https://apify.com/amygraphics/conference-speakers-scraper): "Extract public speakers and committee members from supported conference websites, WikiCFP and Sessionize events"; from $1.50 per 1,000 speakers; 5 total users, 5 monthly users, no ratings; leads with speaker profiles, talks, contacts and a monitor mode. Its README says: "It is not an exactly-once or removal-alert system. State is limited to 20,000 IDs."
- [Google Events API](https://apify.com/johnvc/google-events-api---access-google-events-data): "Scrape Google Events search results"; from $0.01 per 1,000 results plus a setup event; 395 total users, 56 monthly users, 5.00 stars from 4 ratings with no written reviews; leads with Google Events search, date windows, MCP and ticket links. Its README notes: "August 2026. Google retired its dedicated events vertical".
- [Discovering and analyzing conferences for networking with ScrapeGraphAI (n8n template 6728)](https://n8n.io/workflows/6728): free template created by vinci-king-01, last updated 10 months ago; leads with weekly Eventbrite discovery and ScrapeGraphAI speaker, agenda and networking analysis; requires a self-hosted n8n instance and ScrapeGraphAI API credentials.
- [Conference networking intelligence from Eventbrite with ScrapeGraphAI (n8n template 6568)](https://n8n.io/workflows/6568): free template created by vinci-king-01, last updated 10 months ago; leads with Eventbrite conference networking intelligence and AI speaker prioritization; also requires self-hosted n8n and ScrapeGraphAI credentials.

## Applied

- Title: `Pretalx Conferences Monitor with n8n, Slack, Google Sheets and an ICS calendar`
- Repository: `benthepythondev00/pretalx-conferences-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/pretalx-conferences-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the Pretalx Conferences Scraper Apify Actor, keep public pretalx.com conferences inside a date window, filter by keyword and timezone, skip event slugs delivered in the last 365 days, and send a digest to Slack with optional Google Sheets rows and an ICS calendar file.
- Description: Leads with the concrete output (event slug, title, URL, start and end dates, timezone, public flag, days until start, duration, status, source and scrape timestamp), both delivery paths (n8n and GitHub Action), zero-database 365-day slug dedupe, local date, keyword and timezone filters, the ICS calendar output and dated Apify cost facts. The FAQ answers cost, dedupe, filters, calendar export, credentials and empty runs.
- Why: The only Apify Pretalx actor is session-level and needs event URLs, while 10times and Google Events actors cover other directories. The two n8n conference templates are self-hosted Eventbrite plus ScrapeGraphAI pipelines that need an extra API key and focus on speaker networking. No existing workflow package monitors the public pretalx.com event directory with a date window, keyword and timezone filters, 365-day dedupe, Slack digest, Google Sheets rows and an ICS calendar.

## Feature baseline

- Scheduled execution: baseline (6 of 6 rivals; every Apify actor can run on an Apify schedule and both n8n templates have a schedule trigger); ours: yes, tested by `test_workflow_shape` and the Action cron example in README
- Structured event or session fields: baseline (6 of 6 rivals); ours: yes, tested by `test_committed_real_run_and_snapshot` and `test_runner_parse_and_filters`
- No LLM provider key required: baseline (4 of 6 rivals; both n8n templates require ScrapeGraphAI credentials); ours: yes, no LLM key or provider appears in the bundle, checked by `test_docs_and_metadata`
- Event coverage across the public pretalx.com directory: differentiator (0 of 6 rivals; the only Pretalx actor requires 1 to 10 event URLs and returns sessions); ours: yes, tested by the live 3-row run in `examples/real-run.json` and `test_runner_parse_and_filters`
- Keyword filter on event title or slug: baseline (2 of 6 rivals: 10times Events Scraper keyword and Conference Speakers Scraper search keyword); ours: yes, tested by `test_code_node_harness` and `test_runner_parse_and_filters`
- Timezone filter: differentiator (0 of 6 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_parse_and_filters`
- Date window filter: baseline (3 of 6 rivals: Conference Agenda exact `dateFilter`, 10times date range, Google Events date windows); ours: yes, tested by `test_code_node_harness` and `test_runner_parse_and_filters`
- Duplicate prevention across scheduled runs by event slug: differentiator (1 of 6 rivals has actor-side speaker monitor state in Conference Speakers Scraper, with a 20,000 ID state cap; no workflow package ships event slug dedupe); ours: yes, tested by `test_code_node_harness`, `test_runner_apply_seen` and `test_cli_against_mock_apify_endpoint_with_state`
- Slack digest plus Google Sheets rows: differentiator (0 of 6 rivals ship a ready workflow with both delivery steps); ours: yes, configured in the workflow JSON and digest format tested by `test_code_node_harness` and `test_runner_format_digest`
- ICS calendar export: differentiator (0 of 6 rivals); ours: yes, tested by `test_runner_build_ics`
- GitHub Action plus release in the same package: differentiator (0 of 6 rivals); ours: yes, tested by `test_docs_and_metadata`, `test_cli_against_mock_apify_endpoint_with_state` and published as tag `v1.0.0`
- Speaker and session abstracts, rooms and tracks: differentiator (Conference Agenda & Speaker Scraper, Conference Speakers Scraper, 10times Events Scraper); ours: missing (event-level rows only; the event link opens the full pretalx schedule)
- AI networking scoring or summaries: differentiator (n8n templates 6728 and 6568); ours: missing (deterministic filters only, no LLM key)

## AI search (GEO/AEO)

- "How do I monitor new Pretalx conferences in n8n?": answered by the README "Quick start in n8n" steps and the workflow sticky note.
- "Is there an n8n workflow for pretalx conference discovery?": answered by the README title, intro and FAQ "Is there an n8n workflow for pretalx conference discovery?".
- "Can I filter Pretalx conferences by date window, keyword or timezone?": answered by the README "Watch settings" table and FAQ "Can I filter Pretalx conferences by date window, keyword or timezone?".
- "Can I export upcoming Pretalx conferences to an ICS calendar or Google Sheets?": answered by the README "ICS calendar output" section and FAQ.
- "Can I run the Pretalx conferences monitor from GitHub Actions?": answered by the README "GitHub Action" section and `action.yml`.
- "How much does the Pretalx Conferences Scraper cost per run?": answered by the README "Cost" section with dated Free plan event prices and the Actor page link.
- "Does the Pretalx Conferences Scraper need a pretalx login or API key?": answered by the README FAQ "Does the Pretalx Conferences Scraper need a pretalx login or API key?".

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
