import sys
import tomllib
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import news_rankings as news
import run_news_agent as local_runner


class NewsRankingsTests(unittest.TestCase):
    def setUp(self):
        self.as_of = date(2026, 12, 8)
        self.raw = {
            "state_name": "Gujarat", "city": "Ahmedabad", "project_name": "Example campus",
            "event_type": "facility", "stage": "operational", "impact": 1,
            "confidence": 0.9, "published_at": "2026-12-07", "title": "Example campus opens",
            "summary": "A test-only facility reached operation.",
            "source_urls": ["https://example.org/article"],
        }

    def test_validation_rejects_unknown_state_and_missing_evidence(self):
        states = news.canonical_states()
        event = news.validate_event(self.raw, states, self.as_of)
        self.assertEqual(event["state_id"], "IN-GJ")
        self.assertRaises(ValueError, news.validate_event, {**self.raw, "state_name": "Unknown"}, states, self.as_of)
        self.assertRaises(ValueError, news.validate_event, {**self.raw, "source_urls": []}, states, self.as_of)

    def test_publication_timestamps_use_utc_calendar_date(self):
        states = news.canonical_states()
        event = news.validate_event({**self.raw, "published_at": "2026-12-07T16:48:02Z"}, states, self.as_of)
        self.assertEqual(event["published_at"], "2026-12-07")
        offset_event = news.validate_event({**self.raw, "published_at": "2026-12-08T01:30:00+05:30"}, states, self.as_of)
        self.assertEqual(offset_event["published_at"], "2026-12-07")
        self.assertRaises(ValueError, news.validate_event,
                          {**self.raw, "published_at": "2026-12-07T16:48:02"}, states, self.as_of)

    def test_duplicate_reports_merge_and_news_direction_changes_score(self):
        states = news.canonical_states()
        first = news.validate_event(self.raw, states, self.as_of)
        second = news.validate_event({**self.raw, "source_urls": ["https://example.org/second"]}, states, self.as_of)
        merged = news.merge_events([first], [second], self.as_of)
        self.assertEqual(len(merged), 1)
        self.assertEqual(len(merged[0]["source_urls"]), 2)
        positive, _ = news.momentum(merged, self.as_of)
        negative, _ = news.momentum([{**first, "impact": -1}], self.as_of)
        self.assertGreater(positive, 0.5)
        self.assertLess(negative, 0.5)
        weights = [0.19] * 5 + [0.05]
        base = [0.5] * 5
        self.assertGreater(news.topsis(base + [positive], weights), news.topsis(base + [0.5], weights))
        self.assertLess(news.topsis(base + [negative], weights), news.topsis(base + [0.5], weights))

    def test_baseline_has_26_feasible_states(self):
        rankings = news.rank_rows([], self.as_of)
        self.assertEqual(len(rankings), 26)
        self.assertTrue(all(row["news_momentum"] == 0.5 for row in rankings))
        self.assertTrue(all(row["baseline_balanced_rank"] == row["updated_balanced_rank"] for row in rankings))
        self.assertTrue(all(row["baseline_balanced_score"] == row["updated_balanced_score"] for row in rankings))

    def test_local_runner_passes_mcp_keys_by_environment_name(self):
        command = local_runner.build_command("codex", "npx", Path("events.json"))
        joined = " ".join(command)
        self.assertIn("--ignore-user-config", command)
        self.assertIn("--sandbox read-only", joined)
        self.assertIn('approval_policy="never"', command)
        self.assertIn("features.shell_tool=false", command)
        self.assertEqual(joined.count('default_tools_approval_mode="approve"'), 2)
        self.assertIn("TAVILY_API_KEY", joined)
        self.assertIn("GNEWS_API_KEY", joined)
        self.assertIn("https://mcp.gnews.io/", joined)
        self.assertNotIn("NEWSAPI_KEY", joined)
        header_override = next(value for value in command if value.startswith("mcp_servers.gnews.env_http_headers="))
        parsed = tomllib.loads("headers = " + header_override.split("=", 1)[1])
        self.assertEqual(parsed["headers"], {"X-Api-Key": "GNEWS_API_KEY"})
        self.assertNotIn("your_api_key_here", joined)


if __name__ == "__main__":
    unittest.main()
