#!/usr/bin/env python3
"""Run the Pretalx Conferences Scraper Apify Actor and save upcoming conference rows, digest and ICS.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~pretalx-conferences-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/pretalx-conferences-scraper"
PRETALX_EVENT_BASE = "https://pretalx.com"
SEEN_TTL_DAYS = 365
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def parse_date(value: object) -> date | None:
    text = clean(value)[:10]
    if not DATE_RE.match(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def parse_keywords(keywords: object) -> list[str]:
    raw = keywords if isinstance(keywords, list) else str(keywords or "").split(",")
    terms = [clean(term) for term in raw if clean(term)]
    for term in terms:
        if len(term) > 100:
            raise ValueError("each keyword must be 100 characters or fewer")
    return terms


def validate_filters(*, days_ahead: object, keywords: object = "", timezone_filter: object = "") -> None:
    if isinstance(days_ahead, bool):
        raise ValueError("days_ahead must be an integer between 1 and 3650")
    try:
        limit = int(days_ahead)
    except (TypeError, ValueError) as exc:
        raise ValueError("days_ahead must be an integer between 1 and 3650") from exc
    if not 1 <= limit <= 3650:
        raise ValueError("days_ahead must be between 1 and 3650")
    parse_keywords(keywords)
    if len(clean(timezone_filter)) > 64:
        raise ValueError("timezone must be 64 characters or fewer")


def build_input(*, max_results: object = 100) -> dict:
    if isinstance(max_results, bool):
        raise ValueError("max_results must be an integer between 1 and 1000")
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    return {"maxResults": limit}


def pick_title(row: dict) -> str:
    title = clean(row.get("en"))
    if title:
        return title
    name = row.get("name")
    if isinstance(name, dict):
        title = clean(name.get("en")) or next((clean(value) for value in name.values() if clean(value)), "")
    else:
        title = clean(name) or clean(row.get("title"))
    return title or "Untitled event"


def parse_events(
    response: object,
    *,
    days_ahead: int = 180,
    keywords: object = "",
    timezone_filter: object = "",
    include_past: bool = False,
    today: date | str | None = None,
) -> list[dict]:
    """Accept the dataset JSON array, a single item, or a wrapped data object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    flat: list[object] = []
    for row in rows:
        if isinstance(row, list):
            flat.extend(row)
        else:
            flat.append(row)
    if today is None:
        today = datetime.now(timezone.utc).date()
    elif isinstance(today, str):
        today = date.fromisoformat(today)
    cutoff = today + timedelta(days=int(days_ahead))
    terms = [term.lower() for term in parse_keywords(keywords)]
    tz_filter = clean(timezone_filter).lower()
    seen_slugs: set[str] = set()
    conferences: list[dict] = []
    for row in flat:
        if not isinstance(row, dict) or row.get("status") == "no_results":
            continue
        slug = clean(row.get("slug"))
        if not slug or slug in seen_slugs:
            continue
        date_from = parse_date(row.get("date_from"))
        if date_from is None:
            continue
        date_to = parse_date(row.get("date_to")) or date_from
        if date_to < date_from:
            date_to = date_from
        if not include_past and date_to < today:
            continue
        if date_from > cutoff:
            continue
        timezone_name = clean(row.get("timezone"))
        if tz_filter and timezone_name.lower() != tz_filter:
            continue
        title = pick_title(row)
        if terms and not any(term in title.lower() or term in slug.lower() for term in terms):
            continue
        if date_to < today:
            status = "past"
        elif date_from > today:
            status = "upcoming"
        else:
            status = "ongoing"
        seen_slugs.add(slug)
        conferences.append(
            {
                "event_slug": slug,
                "event_title": title,
                "event_url": f"{PRETALX_EVENT_BASE}/{urllib.parse.quote(slug, safe='')}/",
                "date_from": date_from.isoformat(),
                "date_to": date_to.isoformat(),
                "timezone": timezone_name,
                "is_public": row.get("is_public") is True,
                "days_until": (date_from - today).days,
                "duration_days": (date_to - date_from).days + 1,
                "status": status,
                "source": clean(row.get("source")) or "pretalx conference API",
                "scraped_at": clean(row.get("scraped_at")),
            }
        )
    conferences.sort(key=lambda item: (item["date_from"], item["event_title"].lower(), item["event_slug"]))
    return conferences


def apply_seen(
    conferences: list[dict],
    seen: dict,
    *,
    now_ms: int | None = None,
) -> list[dict]:
    """Drop slugs seen in the last SEEN_TTL_DAYS days and record the delivered rows."""
    now_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    if not isinstance(seen, dict):
        seen = {}
    cutoff = now_ms - SEEN_TTL_DAYS * 24 * 60 * 60 * 1000
    for slug in list(seen):
        stamp = seen[slug]
        if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or stamp < cutoff:
            del seen[slug]
    fresh = []
    for conference in conferences:
        slug = conference["event_slug"]
        if slug in seen:
            continue
        seen[slug] = now_ms
        fresh.append(conference)
    return fresh


def build_scope(
    days_ahead: int,
    keywords: object = "",
    timezone_filter: object = "",
    include_past: bool = False,
) -> str:
    parts = [f"next {days_ahead} days"]
    keyword_text = clean(keywords)
    if keyword_text:
        parts.append(f"keywords: {keyword_text}")
    timezone_text = clean(timezone_filter)
    if timezone_text:
        parts.append(f"timezone: {timezone_text}")
    if include_past:
        parts.append("include past")
    return " | ".join(parts)


def format_digest(conferences: list[dict], scope: str = "") -> str:
    plural = "conference" if len(conferences) == 1 else "conferences"
    header = f"Pretalx conferences: {len(conferences)} {plural}"
    if scope:
        header += f" ({scope})"
    if not conferences:
        return f"{header}\n\nPowered by {ACTOR_URL}"
    lines = []
    for index, conference in enumerate(conferences, start=1):
        dates = conference["date_from"]
        if conference["date_to"] != conference["date_from"]:
            dates = f"{conference['date_from']} to {conference['date_to']}"
        meta = " | ".join(
            part
            for part in (
                dates,
                conference.get("timezone") or "timezone unknown",
                conference.get("event_url") or "",
            )
            if part
        )
        lines.append(f"{index}. {conference.get('event_title') or 'Untitled event'}\n{meta}")
    return f"{header}\n\n" + "\n\n".join(lines) + f"\n\nPowered by {ACTOR_URL}"


def ics_escape(value: object) -> str:
    text = clean(value)
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def build_ics(conferences: list[dict], now: datetime | None = None) -> str:
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Pretalx Conferences Scraper//n8n workflow//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Pretalx conferences",
    ]
    for conference in conferences:
        start = parse_date(conference.get("date_from"))
        if start is None:
            continue
        end = parse_date(conference.get("date_to")) or start
        if end < start:
            end = start
        description = f"Timezone: {conference.get('timezone') or 'unknown'}. Source: {ACTOR_URL}"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{ics_escape(conference.get('event_slug'))}@pretalx.com",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{start.strftime('%Y%m%d')}",
                f"DTEND;VALUE=DATE:{(end + timedelta(days=1)).strftime('%Y%m%d')}",
                f"SUMMARY:{ics_escape(conference.get('event_title'))}",
                f"URL:{conference.get('event_url') or ''}",
                f"DESCRIPTION:{ics_escape(description)}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def request_conferences(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "pretalx-conferences-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<PRETALX_EOF\n{value}\nPRETALX_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def load_state(path: pathlib.Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if isinstance(data, dict) and isinstance(data.get("seen"), dict):
        return data["seen"]
    return data if isinstance(data, dict) else {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Pretalx Conferences Scraper Actor and save conference rows.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("PRETALX_APIFY_TOKEN"))
    parser.add_argument("--max-results", type=int, default=env_int("PRETALX_MAX_RESULTS", 100))
    parser.add_argument("--days-ahead", type=int, default=env_int("PRETALX_DAYS_AHEAD", 180))
    parser.add_argument("--keywords", default=os.environ.get("PRETALX_KEYWORDS", ""))
    parser.add_argument("--timezone", default=os.environ.get("PRETALX_TIMEZONE", ""))
    parser.add_argument(
        "--include-past",
        action="store_true",
        default=env_bool("PRETALX_INCLUDE_PAST", False),
        help="Keep conferences that already ended inside the returned Actor rows",
    )
    parser.add_argument(
        "--state-file",
        default=os.environ.get("PRETALX_STATE_FILE", ""),
        help="Optional JSON file remembering delivered event slugs for 365 days",
    )
    parser.add_argument("--output", default=os.environ.get("PRETALX_OUTPUT_PATH", "pretalx-conferences.json"))
    parser.add_argument("--ics", default=os.environ.get("PRETALX_ICS_PATH", ""))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("PRETALX_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and exit without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(max_results=args.max_results)
        validate_filters(days_ahead=args.days_ahead, keywords=args.keywords, timezone_filter=args.timezone)
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    filters = {
        "daysAhead": args.days_ahead,
        "keywords": parse_keywords(args.keywords),
        "timezone": clean(args.timezone),
        "includePast": bool(args.include_past),
    }
    if args.dry_run:
        print(json.dumps({"endpoint": args.endpoint, "input": payload, "filters": filters}, indent=2))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_conferences(args.endpoint, payload, args.token, probe=args.probe)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    conferences = parse_events(
        response,
        days_ahead=args.days_ahead,
        keywords=args.keywords,
        timezone_filter=args.timezone,
        include_past=args.include_past,
    )
    if args.state_file:
        state_path = pathlib.Path(args.state_file)
        seen = load_state(state_path)
        conferences = apply_seen(conferences, seen)
        if state_path.parent and not state_path.parent.exists():
            state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps({"seen": seen}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    scope = build_scope(args.days_ahead, args.keywords, args.timezone, args.include_past)
    digest = format_digest(conferences, scope)
    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(conferences, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    outputs = {"count": str(len(conferences)), "digest": digest, "output_path": str(output_path)}
    if args.ics:
        ics_path = pathlib.Path(args.ics)
        if ics_path.parent and not ics_path.parent.exists():
            ics_path.parent.mkdir(parents=True, exist_ok=True)
        ics_path.write_text(build_ics(conferences), encoding="utf-8")
        outputs["ics_path"] = str(ics_path)

    print(digest)
    print(f"\nSaved {len(conferences)} conference rows to {output_path}")
    if args.github_output:
        write_github_output(args.github_output, outputs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
