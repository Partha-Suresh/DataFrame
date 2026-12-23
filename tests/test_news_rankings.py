import json
import sys
import tempfile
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
        command = local_runner.build_command("claude", "npx")
        joined = " ".join(command)
        self.assertIn("--strict-mcp-config", command)
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertEqual(command[command.index("--permission-mode") + 1], "dontAsk")
        self.assertIn("--no-session-persistence", command)
        allowed = command[command.index("--allowedTools") + 1:command.index("--permission-mode")]
        self.assertEqual(sorted(allowed), sorted(local_runner.ALLOWED_TOOLS))
        config = json.loads(command[command.index("--mcp-config") + 1])["mcpServers"]
        self.assertEqual(config["tavily"]["env"], {"TAVILY_API_KEY": "${TAVILY_API_KEY}"})
        self.assertEqual(config["gnews"]["url"], "https://mcp.gnews.io/")
        self.assertEqual(config["gnews"]["headers"], {"X-Api-Key": "${GNEWS_API_KEY}"})
        schema = json.loads(command[command.index("--json-schema") + 1])
        self.assertEqual(schema["required"], ["retrieval_status", "events"])
        self.assertNotIn("NEWSAPI_KEY", joined)
        self.assertNotIn("your_api_key_here", joined)

    def test_local_runner_extracts_structured_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "events.json"
            local_runner.write_structured_result(
                json.dumps({"is_error": False, "structured_output": {"retrieval_status": "complete", "events": []}}), out)
            self.assertEqual(json.loads(out.read_text()), {"retrieval_status": "complete", "events": []})
            with self.assertRaises(RuntimeError):
                local_runner.write_structured_result(json.dumps({"is_error": True, "result": "MCP failed"}), out)

if __name__ == "__main__":
    unittest.main()
