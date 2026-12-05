import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from harness import autorun, model, vault


class Queue(unittest.TestCase):
    def test_domains_normalised_deduped_in_order(self):
        rows = [{"Domain": "HTTPS://www.Slot-A.com/x"}, {"Domain": "slot-a.com"}, {"Domain": "not a domain"},
                {"Domain": "b.co.id"}, {}]
        self.assertEqual(autorun.domains(rows), ["slot-a.com", "b.co.id"])

    def test_queue_skips_done_and_given_up(self):
        q = autorun.queue(["a.com", "b.com", "c.com"], done=lambda d: d == "a.com", given_up={"c.com": "timeout"})
        self.assertEqual(q, ["b.com"])

    def test_done_needs_claims_and_a_classify_without_error(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(vault, "OUT", Path(t)):
            d = Path(t) / "x.com"
            d.mkdir()
            self.assertFalse(autorun.is_done("x.com"))
            (d / "claims.json").write_text("{}")
            (d / "classify.json").write_text(json.dumps({"error": "TypeError"}))
            self.assertFalse(autorun.is_done("x.com"))  # DeepSeek failed: retry it
            (d / "classify.json").write_text(json.dumps({"skipped": "home page returned HTTP 403"}))
            self.assertTrue(autorun.is_done("x.com"))


def _resp(content):
    return SimpleNamespace(choices=None if content is None else [SimpleNamespace(message=SimpleNamespace(content=content))])


class ModelRetries(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("NETRA_API_KEY", "test")
        for p in (mock.patch.object(model, "wait_slot"), mock.patch.object(model.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)

    def _client(self, replies):
        create = mock.Mock(side_effect=replies)
        c = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        return mock.patch.object(model, "_client", return_value=c), create

    def test_empty_choices_are_retried_not_a_crash(self):  # Netra sometimes answers HTTP 200 with choices=None
        p, create = self._client([_resp(None), _resp(""), _resp("ok")])
        with p:
            self.assertEqual(model.chat([{"role": "user", "content": "hi"}]), "ok")
        self.assertEqual(create.call_count, 3)

    def test_chat_gives_none_after_all_retries(self):
        p, _ = self._client([_resp(None)] * 3)
        with p:
            self.assertIsNone(model.chat([{"role": "user", "content": "hi"}], retries=3))

    def test_ask_json_asks_again_on_prose(self):
        p, create = self._client([_resp("Sure! here it is"), _resp('{"category": "judol"}')])
        with p:
            self.assertEqual(model.ask_json("s", "u"), {"category": "judol"})
        self.assertEqual(create.call_count, 2)

    def test_parse_json(self):
        self.assertEqual(model.parse_json('text {"a": 1} more'), {"a": 1})
        self.assertIsNone(model.parse_json("no json"))
        self.assertIsNone(model.parse_json("{}"))


if __name__ == "__main__":
    unittest.main()
