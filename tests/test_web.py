"""Tests for the local web app (web/server.py), using the mock model only."""
import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from web import server

EXAMPLE = Path(server.EXAMPLES) / "resume_screening.json"


class PayloadTests(unittest.TestCase):
    def test_example_payload(self):
        p = server.memo_payload(json.loads(EXAMPLE.read_text(encoding="utf-8")), origin="example")
        self.assertEqual(len(p["sections"]), 14)
        lean = p["lean"]
        self.assertTrue(lean["lean"].startswith("The advisor leans"))
        self.assertEqual(len(lean["would_change_items"]), 3)
        self.assertTrue(lean["dissent_effect"].startswith("Revised"))
        self.assertIn("reasoning", lean)
        self.assertGreater(len(p["challenged_claims"]), 0)
        self.assertGreater(len(p["questions"]), 0)
        # source lists are removed from the prose and every cited id resolves
        for s in p["sections"]:
            self.assertNotIn("Sources cited in this", s["text"])
            for i in s["cited"]:
                self.assertIn(i, p["sources"])
        self.assertNotIn("The following is advice offered", p["sections"][9]["text"])

    def test_parse_lean_handles_markdown_labels(self):
        parts = server._parse_lean("**Lean:** Wait.\n\n**Confidence:** Low - thin data.\n\n"
                                   "**What would change this lean:**\n1. A\n2. B\n\n"
                                   "**Effect of the dissenting case:** Refined - narrower.")
        self.assertEqual(parts["lean"], "Wait.")
        self.assertEqual(parts["would_change_items"], ["A", "B"])
        self.assertTrue(parts["dissent_effect"].startswith("Refined"))


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, path, body=None, headers=None):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json",
                                                                          **(headers or {})})
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_page_and_config(self):
        status, body = self.req("/")
        self.assertEqual(status, 200)
        self.assertIn(b"What decision are", body)
        self.assertIn(b"facing?", body)
        status, body = self.req("/api/config")
        cfg = json.loads(body)
        self.assertGreater(cfg["kb_count"], 30)
        self.assertNotIn("key", json.dumps(cfg).lower().replace("live_available", ""))

    def test_watching_steps_does_not_change_the_memo(self):
        scenario = "A plant manager must decide whether to delay a product launch after a supplier audit found gaps."
        watched = server.Run(scenario, "", False, None)
        watched._work()
        plain = server.Run(scenario, "", False, None)
        plain._watch = lambda builder: None
        plain._work()
        strip = lambda m: {k: v for k, v in m.to_dict().items() if k not in ("generated_date", "usage")}
        self.assertEqual(strip(watched.memo), strip(plain.memo))
        self.assertTrue(watched.previews)
        self.assertFalse(plain.previews)

    def test_static_cannot_escape(self):
        status, _ = self.req("/static/../server.py")
        self.assertEqual(status, 404)

    def test_mock_run_end_to_end_and_decision(self):
        scenario = "A plant manager must decide whether to delay a product launch after a supplier audit found gaps."
        status, body = self.req("/api/runs", {"scenario": scenario, "prior_view": "Delay it.", "live": False})
        self.assertEqual(status, 202)
        run_id = json.loads(body)["id"]
        for _ in range(100):
            snap = json.loads(self.req(f"/api/runs/{run_id}")[1])
            if snap["status"] != "running":
                break
            time.sleep(0.1)
        self.assertEqual(snap["status"], "done", snap.get("error"))
        self.assertEqual(len(snap["steps"]), snap["total"])
        memo = snap["memo"]
        self.assertTrue(memo["is_demo"])
        # each step's output is kept for the live progress page
        for key in ("Evidence and Uncertainty", "gate1", "gate2", "gate3", "gate4", "questions"):
            self.assertIn(key, snap["previews"])
        self.assertIn("lean", snap["previews"]["gate4"])
        self.assertEqual(memo["prior_view"], "Delay it.")
        status, body = self.req(f"/api/runs/{run_id}/decision", {"decision": "Delayed two weeks",
                                                                  "decision_maker": "J. Doe, plant manager"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["memo"]["human_decision"]["decision"], "Delayed two weeks")
        status, body = self.req(f"/api/runs/{run_id}/memo.txt")
        self.assertIn(b"Delayed two weeks", body)

    def test_rejects_short_scenario_live_without_key_and_cross_origin(self):
        self.assertEqual(self.req("/api/runs", {"scenario": "too short"})[0], 400)
        if not server._has_key():
            status, body = self.req("/api/runs", {"scenario": "x " * 40, "live": True})
            self.assertEqual(status, 400)
        status, _ = self.req("/api/runs", {"scenario": "x " * 40}, headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)

    def test_view_saved_file(self):
        status, body = self.req("/api/view", json.loads(EXAMPLE.read_text(encoding="utf-8")))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["origin"], "file")
        self.assertEqual(self.req("/api/view", {"not": "a memo"})[0], 400)


if __name__ == "__main__":
    unittest.main()
