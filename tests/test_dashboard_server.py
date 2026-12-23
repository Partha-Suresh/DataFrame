import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dashboard_server as dashboard


class DashboardServerTests(unittest.TestCase):
    def setUp(self):
        self.original_runner = dashboard.run_update
        self.updated = threading.Event()

        def fake_update():
            with dashboard.LOCK:
                dashboard.STATUS.update(state="complete", finished_at="2026-12-08T00:00:00+00:00")
            self.updated.set()

        dashboard.run_update = fake_update
        with dashboard.LOCK:
            dashboard.STATUS.update(state="idle", started_at=None, finished_at=None, error=None)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        dashboard.run_update = self.original_runner

    def test_dashboard_and_local_update_endpoint(self):
        with urllib.request.urlopen(self.base + "/api/dashboard") as response:
            data = json.load(response)
        self.assertEqual(len(data["baseline"]), 26)
        self.assertIn("events", data)

        outside = urllib.request.Request(self.base + "/api/news/update", data=b"", method="POST",
                                         headers={"Origin": "http://example.com"})
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(outside)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

        local = urllib.request.Request(self.base + "/api/news/update", data=b"", method="POST",
                                       headers={"Origin": "http://127.0.0.1:5173"})
        with urllib.request.urlopen(local) as response:
            self.assertEqual(response.status, 202)
        self.assertTrue(self.updated.wait(timeout=2))

    def test_explain_endpoint_is_local_only_and_returns_answer(self):
        original_ask = dashboard.explain_agent.ask
        seen = {}

        def fake_ask(payload):
            seen.update(payload)
            return "Because the grid score is low."

        dashboard.explain_agent.ask = fake_ask
        try:
            body = json.dumps({"question": "Why?", "label": "Chennai", "ids": {"districtId": "IN-TN-D011"}}).encode()
            outside = urllib.request.Request(self.base + "/api/explain", data=body, method="POST",
                                             headers={"Origin": "http://example.com", "Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(outside)
            self.assertEqual(error.exception.code, 403)
            error.exception.close()
            self.assertEqual(seen, {})

            local = urllib.request.Request(self.base + "/api/explain", data=body, method="POST",
                                           headers={"Origin": "http://127.0.0.1:5173", "Content-Type": "application/json"})
            with urllib.request.urlopen(local) as response:
                self.assertEqual(json.load(response), {"answer": "Because the grid score is low."})
            self.assertEqual(seen["ids"], {"districtId": "IN-TN-D011"})
        finally:
            dashboard.explain_agent.ask = original_ask

    def test_explain_prompt_carries_project_data_for_ids(self):
        import explain_agent
        prompt = explain_agent.build_prompt({"question": "Why not?", "label": "Gujarat", "ids": {"stateId": "IN-GJ", "evil": "x"}})
        self.assertIn("QUESTION: Why not?", prompt)
        self.assertIn('"state_stage1"', prompt)
        self.assertNotIn("evil", prompt)
        command = explain_agent.build_command("claude")
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", command)


if __name__ == "__main__":
    unittest.main()
