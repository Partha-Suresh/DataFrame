"""Validate weekly news evidence and recalculate an auditable six-criterion TOPSIS."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
NEWS_DIR = ROOT / "data" / "news"
EVENTS_PATH = NEWS_DIR / "events.json"
RANKINGS_PATH = NEWS_DIR / "state_news_rankings.csv"
BRIEFING_PATH = NEWS_DIR / "weekly_briefing.md"
STATE_PATH = ROOT / "clean" / "dim_state.csv"
STAGE2_PATH = ROOT / "clean" / "stage2_multiobjective_ranking.csv"
BASE_WEIGHTS = {
    "balanced": [0.20, 0.20, 0.20, 0.20, 0.20],
    "green_hyperscale": [0.35, 0.35, 0.15, 0.10, 0.05],
    "cost_optimized": [0.25, 0.15, 0.20, 0.35, 0.05],
    "market_first": [0.25, 0.15, 0.15, 0.10, 0.35],
}
OBJECTIVES = ["score_grid", "score_renewable", "score_water", "score_land_affordability", "score_ecosystem"]
NEWS_WEIGHT = 0.05
LOOKBACK_DAYS = 180
HALF_LIFE_DAYS = 90
STAGE_WEIGHT = {
    "proposed": 0.35, "approved": 0.65, "under_construction": 0.8,
    "operational": 1.0, "policy_enacted": 0.8, "delayed": 0.7,
    "cancelled": 1.0, "other": 0.25,
}


def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def canonical_states() -> dict[str, tuple[str, str]]:
    with STATE_PATH.open(encoding="utf-8-sig", newline="") as handle:
        return {row["state_name"].casefold(): (row["state_id"], row["state_name"])
                for row in csv.DictReader(handle)}


def event_id(event: dict) -> str:
    key = "|".join(str(event[field]).casefold().strip()
                   for field in ("state_id", "project_name", "event_type", "stage"))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def publication_date(value: str) -> date:
    """Accept a UTC date or an ISO timestamp and store its UTC calendar date."""
    try:
        return date.fromisoformat(value)
    except ValueError:
        published_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if published_at.tzinfo is None:
            raise ValueError(f"Publication timestamp needs a timezone: {value!r}")
        return published_at.astimezone(timezone.utc).date()


def validate_event(raw: dict, states: dict, as_of: date) -> dict:
    state_key = str(raw["state_name"]).strip().casefold()
    if state_key not in states:
        raise ValueError(f"Unknown State/UT: {raw['state_name']!r}")
    state_id, state_name = states[state_key]
    published = publication_date(raw["published_at"])
    if not as_of - timedelta(days=LOOKBACK_DAYS) <= published <= as_of:
        raise ValueError(f"Publication date outside {LOOKBACK_DAYS}-day window: {published}")
    if raw["impact"] not in (-1, 0, 1) or type(raw["impact"]) is not int:
        raise ValueError("impact must be -1, 0, or 1")
    confidence = float(raw["confidence"])
    if not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ValueError("confidence must be between 0 and 1")
    if raw["stage"] not in STAGE_WEIGHT:
        raise ValueError("Unknown event stage")
    urls = sorted(set(str(url).strip() for url in raw["source_urls"]))
    if not urls or any(urlparse(url).scheme != "https" or not urlparse(url).netloc for url in urls):
        raise ValueError("Every event needs an HTTPS evidence URL")
    event = {
        "state_id": state_id,
        "state_name": state_name,
        "city": str(raw["city"]).strip()[:100],
        "project_name": str(raw["project_name"]).strip()[:160],
        "event_type": str(raw["event_type"]),
        "stage": str(raw["stage"]),
        "impact": raw["impact"],
        "confidence": confidence,
        "published_at": published.isoformat(),
        "title": str(raw["title"]).strip()[:240],
        "summary": str(raw["summary"]).strip()[:600],
        "source_urls": urls,
    }
    if not event["project_name"] or not event["title"] or not event["summary"]:
        raise ValueError("Event requires a project, title, and summary")
    event["event_id"] = event_id(event)
    return event


def load_existing() -> list[dict]:
    if not EVENTS_PATH.exists():
        return []
    data = json.loads(EVENTS_PATH.read_text(encoding="utf-8"))
    return data["events"]


def merge_events(existing: list[dict], incoming: list[dict], as_of: date) -> list[dict]:
    merged = {event["event_id"]: event for event in existing
              if date.fromisoformat(event["published_at"]) >= as_of - timedelta(days=LOOKBACK_DAYS)}
    for event in incoming:
        old = merged.get(event["event_id"])
        if old:
            event["source_urls"] = sorted(set(old["source_urls"] + event["source_urls"]))
            if old["published_at"] > event["published_at"]:
                event["published_at"] = old["published_at"]
        merged[event["event_id"]] = event
    return sorted(merged.values(), key=lambda event: (event["published_at"], event["event_id"]), reverse=True)


def momentum(events: list[dict], as_of: date) -> tuple[float, int]:
    signed = 0.0
    relevant = 0
    for event in events:
        if event["impact"] == 0:
            continue
        age = (as_of - date.fromisoformat(event["published_at"])).days
        if age < 0 or age > LOOKBACK_DAYS:
            continue
        decay = 2 ** (-age / HALF_LIFE_DAYS)
        signed += event["impact"] * event["confidence"] * STAGE_WEIGHT[event["stage"]] * decay
        relevant += 1
    return 0.5 + 0.5 * math.tanh(signed / 3.0), relevant


def topsis(scores: list[float], weights: list[float]) -> float:
    positive = math.sqrt(sum(weight * (1 - value) ** 2 for value, weight in zip(scores, weights)))
    negative = math.sqrt(sum(weight * value ** 2 for value, weight in zip(scores, weights)))
    return negative / (positive + negative) if positive + negative else 0.5


def rank_rows(events: list[dict], as_of: date) -> list[dict]:
    active_news = any(event["impact"] != 0 and
                      0 <= (as_of - date.fromisoformat(event["published_at"])).days <= LOOKBACK_DAYS
                      for event in events)
    by_state: dict[str, list[dict]] = {}
    for event in events:
        by_state.setdefault(event["state_id"], []).append(event)
    with STAGE2_PATH.open(encoding="utf-8-sig", newline="") as handle:
        baseline = list(csv.DictReader(handle))
    results = []
    for row in baseline:
        news_score, count = momentum(by_state.get(row["state_id"], []), as_of)
        scores = [float(row[field]) for field in OBJECTIVES] + [news_score]
        result = {"state_id": row["state_id"], "state_name": row["state_name"],
                  "news_momentum": round(news_score, 6), "news_event_count": count}
        for profile, original_weights in BASE_WEIGHTS.items():
            weights = [(1 - NEWS_WEIGHT) * weight for weight in original_weights] + [NEWS_WEIGHT]
            result[f"baseline_{profile}_score"] = round(float(row[f"topsis_{profile}"]), 6)
            result[f"baseline_{profile}_rank"] = int(row[f"rank_{profile}"])
            result[f"updated_{profile}_score"] = (round(topsis(scores, weights), 6) if active_news
                                                  else result[f"baseline_{profile}_score"])
        results.append(result)
    for profile in BASE_WEIGHTS:
        ordered = sorted(results, key=lambda row: (-row[f"updated_{profile}_score"], row["state_id"]))
        for rank, row in enumerate(ordered, 1):
            row[f"updated_{profile}_rank"] = rank
            row[f"rank_change_{profile}"] = row[f"baseline_{profile}_rank"] - rank
    return sorted(results, key=lambda row: row["updated_balanced_rank"])


def write_outputs(events: list[dict], rankings: list[dict], as_of: date) -> None:
    NEWS_DIR.mkdir(parents=True, exist_ok=True)
    EVENTS_PATH.write_text(json.dumps({"as_of": as_of.isoformat(), "events": events}, indent=2,
                                     ensure_ascii=False) + "\n", encoding="utf-8")
    with RANKINGS_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rankings[0]))
        writer.writeheader()
        writer.writerows(rankings)
    recent = [event for event in events if date.fromisoformat(event["published_at"]) >= as_of - timedelta(days=7)]
    lines = ["# Weekly India data-centre developments", "", f"As of {as_of.isoformat()} (UTC).",
             "", "The updated ranks use a 5% news-momentum criterion for the 26 Stage 1 feasible States/UTs.",
             "The original Stage 2 ranks are retained for comparison. News cannot override feasibility gates.",
             "", "## Balanced TOPSIS: top 10", "",
             "| State | Original rank | Updated rank | Change | News momentum |", "| --- | ---: | ---: | ---: | ---: |"]
    for row in rankings[:10]:
        lines.append(f"| {row['state_name']} | {row['baseline_balanced_rank']} | {row['updated_balanced_rank']} | {row['rank_change_balanced']:+d} | {row['news_momentum']:.3f} |")
    lines.extend(["", "## Developments published in the last seven days", ""])
    if not recent:
        lines.append("No qualifying state-specific developments were found in the latest run.")
    for event in recent:
        direction = {1: "Positive", -1: "Negative", 0: "Neutral"}[event["impact"]]
        title = re.sub(r"[\[\]]", "", event["title"])
        lines.append(f"- **{event['state_name']}** — {direction}, {event['stage'].replace('_', ' ')}: "
                     f"[{title}]({event['source_urls'][0]}) ({event['published_at']}). {event['summary']}")
    BRIEFING_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    prompt = sub.add_parser("prompt")
    prompt.add_argument("--output", type=Path, required=True)
    update = sub.add_parser("update")
    update.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    as_of = today_utc()
    if args.command == "prompt":
        template = (ROOT / ".github" / "prompts" / "weekly_news.md").read_text(encoding="utf-8")
        args.output.write_text(template.replace("{START_DATE}", (as_of - timedelta(days=10)).isoformat())
                               .replace("{END_DATE}", as_of.isoformat()), encoding="utf-8")
        return
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    if payload.get("retrieval_status") != "complete":
        raise ValueError("Both MCP providers must complete before rankings are updated")
    states = canonical_states()
    incoming = [validate_event(raw, states, as_of) for raw in payload["events"]]
    events = merge_events(load_existing(), incoming, as_of)
    rankings = rank_rows(events, as_of)
    write_outputs(events, rankings, as_of)
    print(f"Processed {len(incoming)} new events; retained {len(events)}; ranked {len(rankings)} feasible States/UTs")


if __name__ == "__main__":
    main()
