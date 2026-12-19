import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'pretalx-conferences-monitor.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.name === 'Filter conferences and build digest');
assert.ok(node, 'workflow must contain the Code node');
const code = node.parameters.jsCode;

const settings = {
  maxResults: 100,
  daysAhead: 180,
  keywords: '',
  timezone: '',
  includePast: false,
  onlyNew: true,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function iso(offsetDays) {
  const now = new Date();
  const base = Date.parse(now.toISOString().slice(0, 10) + 'T00:00:00Z');
  return new Date(base + offsetDays * 86400000).toISOString().slice(0, 10);
}

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

const upcomingSummit = {
  slug: 'pydata-summit',
  date_from: iso(30),
  date_to: iso(31),
  timezone: 'Europe/Berlin',
  is_public: true,
  en: 'PyData Community Summit',
  source: 'pretalx Conference API',
  scraped_at: '2026-12-17T07:57:37.034876+00:00',
};
const upcomingWorkshop = {
  slug: 'open-source-ai-workshop',
  date_from: iso(120),
  date_to: iso(120),
  timezone: 'America/New_York',
  is_public: true,
  en: 'Open Source AI Workshop',
  source: 'pretalx Conference API',
  scraped_at: '2026-12-17T07:57:37.034947+00:00',
};
const ongoingConference = {
  slug: 'djangocon-europe',
  date_from: iso(-1),
  date_to: iso(2),
  timezone: 'Europe/Berlin',
  is_public: true,
  en: 'DjangoCon Europe',
  source: 'pretalx Conference API',
  scraped_at: '2026-12-17T07:57:37.034963+00:00',
};
const farFuture = {
  slug: 'far-future-summit',
  date_from: iso(400),
  date_to: iso(402),
  timezone: 'UTC',
  is_public: true,
  en: 'Far Future Summit',
};
const pastConference = {
  slug: 'past-conf',
  date_from: iso(-12),
  date_to: iso(-10),
  timezone: 'UTC',
  is_public: true,
  en: 'Past Conference',
};
const newPythonEvent = {
  slug: 'python-web-conference',
  date_from: iso(45),
  date_to: iso(46),
  timezone: 'Europe/Berlin',
  is_public: true,
  en: 'Python Web Conference',
};

// First run: keeps ongoing and in-window upcoming rows, drops past, far-future, no_results and duplicates.
const state = {};
let out = runCode(
  [upcomingWorkshop, upcomingSummit, farFuture, pastConference, ongoingConference, { status: 'no_results' }, upcomingSummit],
  state
);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 3);
assert.equal(out[0].json.subject, 'Pretalx conference monitor: 3 conferences');
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
const rows = out[0].json.conferences;
assert.deepEqual(
  rows.map((row) => row.event_slug),
  ['djangocon-europe', 'pydata-summit', 'open-source-ai-workshop']
);
const summit = rows[1];
assert.equal(summit.event_title, 'PyData Community Summit');
assert.equal(summit.event_url, 'https://pretalx.com/pydata-summit/');
assert.equal(summit.date_from, iso(30));
assert.equal(summit.date_to, iso(31));
assert.equal(summit.duration_days, 2);
assert.equal(summit.days_until, 30);
assert.equal(summit.status, 'upcoming');
assert.equal(summit.is_public, true);
assert.equal(summit.source, 'pretalx Conference API');
assert.equal(rows[0].status, 'ongoing');
assert.equal(rows[0].days_until, -1);
assert.equal(rows[2].status, 'upcoming');
assert.ok(out[0].json.digest.includes('Pretalx conferences: 3 conferences (next 180 days)'));
assert.ok(out[0].json.digest.includes('1. DjangoCon Europe\n' + iso(-1) + ' to ' + iso(2) + ' | Europe/Berlin | https://pretalx.com/djangocon-europe/'));
assert.ok(out[0].json.digest.includes('2. PyData Community Summit\n' + iso(30) + ' to ' + iso(31) + ' | Europe/Berlin | https://pretalx.com/pydata-summit/'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/pretalx-conferences-scraper'));
for (const slug of ['djangocon-europe', 'pydata-summit', 'open-source-ai-workshop']) {
  assert.ok(state.pretalxSeen[slug], `seen missing ${slug}`);
}
assert.ok(!state.pretalxSeen['far-future-summit']);
assert.ok(!state.pretalxSeen['past-conf']);

// Second run with the same rows returns no items, so downstream nodes are skipped.
assert.deepEqual(runCode([upcomingWorkshop, upcomingSummit, ongoingConference], state), []);

// A later run returns only the unseen event.
out = runCode([upcomingSummit, newPythonEvent], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.conferences[0].event_slug, 'python-web-conference');
assert.equal(out[0].json.subject, 'Pretalx conference monitor: 1 conference');
assert.ok(out[0].json.digest.includes('Pretalx conferences: 1 conference (next 180 days)'));

// The empty-result marker, empty input and malformed rows are ignored.
assert.deepEqual(runCode([{ status: 'no_results' }], {}), []);
assert.deepEqual(runCode([], {}), []);
assert.deepEqual(runCode([{ status: 'no_results', slug: 'x', date_from: iso(1) }], {}), []);
assert.deepEqual(runCode([{ slug: 'missing-date', en: 'No date' }], {}), []);

// A nested JSON array item from the HTTP Request node is unwrapped.
out = runCode([[{ ...upcomingSummit, slug: 'nested-event' }]], {});
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.conferences[0].event_slug, 'nested-event');

// Missing en falls back to the name object or slug, and missing timezone shows a clear label.
out = runCode(
  [
    { slug: 'german-event', date_from: iso(10), date_to: iso(10), timezone: '', name: { de: 'Konferenz' } },
    { slug: 'bare-event', date_from: iso(12), date_to: iso(12), timezone: '' },
  ],
  {}
);
assert.equal(out[0].json.conferences[0].event_title, 'Konferenz');
assert.equal(out[0].json.conferences[1].event_title, 'Untitled event');
assert.ok(out[0].json.digest.includes('timezone unknown'));

// Keyword filter matches the title or slug, case-insensitively, and does not mark filtered rows as seen.
const keywordState = {};
out = runCode([upcomingSummit, ongoingConference, newPythonEvent], keywordState, { ...settings, keywords: 'python, djangocon' });
assert.equal(out[0].json.count, 2);
assert.deepEqual(out[0].json.conferences.map((row) => row.event_slug), ['djangocon-europe', 'python-web-conference']);
assert.ok(out[0].json.digest.includes('keywords: python, djangocon'));
assert.ok(!keywordState.pretalxSeen['pydata-summit']);
assert.ok(keywordState.pretalxSeen['djangocon-europe']);

// Timezone filter is exact and case-insensitive.
const tzState = {};
out = runCode([upcomingSummit, ongoingConference, upcomingWorkshop], tzState, { ...settings, timezone: 'europe/berlin' });
assert.equal(out[0].json.count, 2);
assert.deepEqual(out[0].json.conferences.map((row) => row.event_slug), ['djangocon-europe', 'pydata-summit']);
assert.ok(out[0].json.digest.includes('timezone: europe/berlin'));

// onlyNew false reports every matching conference on repeated runs.
const repeatState = {};
const allSettings = { ...settings, onlyNew: false };
assert.equal(runCode([upcomingSummit], repeatState, allSettings)[0].json.count, 1);
assert.equal(runCode([upcomingSummit], repeatState, allSettings)[0].json.count, 1);

// includePast adds already ended rows inside the returned Actor rows.
const pastState = {};
out = runCode([upcomingSummit, pastConference, farFuture], pastState, { ...settings, includePast: true });
assert.equal(out[0].json.count, 2);
assert.deepEqual(out[0].json.conferences.map((row) => row.event_slug), ['past-conf', 'pydata-summit']);
assert.equal(out[0].json.conferences[0].status, 'past');
assert.ok(out[0].json.digest.includes('include past'));

// Seen slugs older than 365 days are pruned and may alert again.
const oldState = {
  pretalxSeen: {
    'pydata-summit': Date.now() - 400 * 24 * 60 * 60 * 1000,
    stale: Date.now() - 400 * 24 * 60 * 60 * 1000,
  },
};
out = runCode([upcomingSummit], oldState);
assert.equal(out[0].json.count, 1);
assert.ok(!('stale' in oldState.pretalxSeen));
assert.ok(oldState.pretalxSeen['pydata-summit'] > Date.now() - 60 * 1000);

console.log('workflow code harness: all checks passed');
