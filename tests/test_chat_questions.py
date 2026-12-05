"""DeepSeek 'ask' blocks: parsed and capped, never run, and they pause an auto-mode run until the team answers."""
import json
import unittest
from unittest import mock

from harness import turns

ASK = '''Saya butuh keputusan tim.
```action
{"action": "ask", "questions": [{"q": "Halaman mana dulu?", "options": ["/deposit", "/promo", 3, {"x": 1}], "predict": 0},
 {"q": "Nama payment gateway?"}, {"q": ""}, {"nope": 1}], "why": "arah penelusuran"}
```
```action
{"action": "stage", "stage": "payment", "why": "would run in auto mode"}
```'''


class T(unittest.TestCase):
    def test_questions_are_validated(self):
        q = turns.questions(ASK)
        self.assertEqual(q, [{"q": "Halaman mana dulu?", "options": ["/deposit", "/promo", "3"], "predict": 0},
                             {"q": "Nama payment gateway?", "options": [], "predict": None}])
        many = {"action": "ask", "questions": [{"q": f"q{i}", "options": list("abcdef"), "predict": 9} for i in range(6)]}
        q = turns.questions("```action\n" + json.dumps(many) + "\n```")
        self.assertEqual(len(q), 4)
        self.assertEqual(q[0]["options"], list("abcd"))
        self.assertIsNone(q[0]["predict"])  # out of range: no prediction shown
        self.assertEqual(turns.questions("no blocks here"), [])

    def test_ask_is_never_runnable(self):
        acts = turns.actions(ASK)
        self.assertIsNone(acts[0])  # not an action kind: never runs, keeps its card slot
        self.assertEqual(turns.runnable(acts, auto=True), [(1, acts[1])])

    def test_ask_pauses_auto_mode(self):
        t = turns.Turn("seed.asia", "s1", auto=True)
        with mock.patch.object(t, "generate", return_value=(0, ASK)) as gen, mock.patch.object(t, "act") as act:
            t.converse()
        gen.assert_called_once()
        act.assert_not_called()  # the stage proposed next to the question waits for the team's answer


if __name__ == "__main__":
    unittest.main()
