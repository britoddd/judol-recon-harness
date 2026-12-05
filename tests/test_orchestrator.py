"""Orchestrator chat: all-seed context, which actions it may take, and that its pseudo-seed reaches only chat routes."""
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from harness import model, orchestrator, turns, vault, web

ORCH = orchestrator.ORCH
ANSWER = ("Kerjakan seed.asia dulu.\n```action\n"
          '{"action": "run", "seed": "seed.asia", "cmd": "all", "why": "est 8 -> 20"}\n```\n'
          '```action\n{"action": "read", "seed": "seed.asia", "path": "content.json", "why": "cek"}\n```')


def fake_stream(msgs, on_wait=None):
    done = any("[harness]" in m["content"] for m in msgs if m["role"] == "user")
    yield "delta", "Selesai." if done else ANSWER
    yield "usage", {}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = [mock.patch.object(vault, "OUT", Path(self.tmp.name)), mock.patch.object(model, "stream", fake_stream),
                  mock.patch.object(model, "available", lambda: True)]
        for x in self.p:
            x.start()
        vault.save("seed.asia", "content", {"keywords": ["slot"], "rule_category": "judol"})
        vault.save("seed.asia", "liveness", {"alive": True, "get": {"status": 200}})

    def tearDown(self):
        for x in self.p:
            x.stop()
        self.tmp.cleanup()

    def test_context_lists_every_seed_but_not_itself(self):
        ctx = orchestrator.context()
        self.assertIn("- seed.asia: est", ctx[1]["content"])
        self.assertNotIn(ORCH, web.seeds())

    def test_action_rules(self):
        self.assertEqual([a and a["action"] for a in turns.actions(ANSWER, ORCH)], ["run", "read"])
        self.assertIsNone(turns.actions(ANSWER, "seed.asia")[0])  # seed chats keep their own kinds: no "run"
        self.assertFalse(orchestrator.act({"action": "run", "seed": "other.com", "cmd": "all"})[0])
        self.assertIn("cmd must be", orchestrator.act({"action": "run", "seed": "seed.asia", "cmd": "cluster"})[1])
        self.assertFalse(orchestrator.act({"action": "read", "seed": "seed.asia", "path": "../../etc/passwd"})[0])
        ok, text = orchestrator.act({"action": "read", "seed": "seed.asia", "path": "content.json"})
        self.assertTrue(ok and "rule_category" in text)
        with mock.patch.object(web, "start_run", return_value=None) as sr:
            self.assertTrue(orchestrator.act({"action": "run", "seed": "seed.asia", "cmd": "all"})[0])
        sr.assert_called_once_with("seed.asia", {"cmd": "all"}, trigger="orchestrator")

    def test_turn_reads_at_once_but_waits_for_run_click(self):
        with mock.patch.object(web, "start_run") as sr:
            self.assertIsNone(turns.ask(ORCH, "o1", "apa dulu?", auto=True))  # auto is ignored for the orchestrator
            while turns.running(ORCH, "o1"):
                time.sleep(0.05)
            sr.assert_not_called()
        msgs = turns.load(ORCH, "o1")["messages"]
        self.assertEqual([m.get("ui") or m["role"] for m in msgs], ["user", "assistant", "run", "assistant"])
        self.assertEqual(msgs[1]["done"], {"1": "auto"})  # the read ran; the run card (k=0) waits for a click

    def test_routes(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), web.H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_port}/api/{ORCH}/"

        def post(op, body):
            r = urllib.request.Request(base + op, json.dumps(body).encode(), {"Content-Type": "application/json"})
            try:
                return urllib.request.urlopen(r).status
            except urllib.error.HTTPError as e:
                return e.code
        try:
            self.assertEqual(post("sessions", {"op": "load", "id": "nope"}), 404)  # route reached: no such session
            self.assertEqual(post("run", {"cmd": "all"}), 404)  # never a pipeline on the pseudo-seed
            self.assertEqual(post("browse", {"op": "open", "arg": "/"}), 404)
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(base + "files")
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
