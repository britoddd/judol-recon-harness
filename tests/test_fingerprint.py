import subprocess
import unittest
from unittest import mock

from harness.stages import fingerprint


class Whatweb(unittest.TestCase):
    def test_timeout_is_recorded_not_raised(self):
        with mock.patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired(["whatweb"], 120)):
            r = fingerprint.whatweb("https://contoh.test/", "UA")
        self.assertIn("timed out", r["whatweb_error"])
        self.assertNotIn("tools", r)  # whatweb gave nothing: do not list it as used

    def test_json_lines_parsed(self):
        done = subprocess.CompletedProcess([], 0, stdout='{"target": "https://contoh.test/", "plugins": {}}\nnoise\n')
        with mock.patch.object(subprocess, "run", return_value=done) as run:
            r = fingerprint.whatweb("https://contoh.test/", "UA")
        self.assertEqual(r["whatweb"][0]["target"], "https://contoh.test/")
        self.assertEqual(r["tools"], ["whatweb"])
        self.assertIn("--read-timeout", run.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
