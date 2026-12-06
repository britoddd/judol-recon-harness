import importlib
import os
import unittest
from unittest import mock

from harness import model

KEYS = ("AI_BASE_URL", "AI_MODEL", "AI_API_KEY", "NETRA_API_KEY", "NETRA_BASE_URL")


def load(**env):
    clean = {k: v for k, v in os.environ.items() if k not in KEYS}
    with mock.patch.dict(os.environ, {**clean, **env}, clear=True):
        return importlib.reload(model)


class ProviderTest(unittest.TestCase):
    def tearDown(self):
        importlib.reload(model)

    def test_default_is_netra(self):
        m = load()
        with mock.patch.dict(os.environ, {"NETRA_API_KEY": "k"}):
            self.assertTrue(m.available())
        self.assertIn("via Netra (api.netraruntime.com)", m.AI_USED)

    def test_nothing_set(self):
        m = load()
        with mock.patch.dict(os.environ, {k: "" for k in KEYS}):
            self.assertFalse(m.available())

    def test_ollama_needs_no_key(self):
        m = load(AI_BASE_URL="http://host.docker.internal:11434/v1/", AI_MODEL="qwen2.5:7b")
        self.assertTrue(m.available())
        self.assertEqual(m.BASE_URL, "http://host.docker.internal:11434/v1")
        self.assertEqual(m.AI_USED, "qwen2.5:7b via host.docker.internal:11434")

    def test_custom_key_wins_over_netra(self):
        with mock.patch.dict(os.environ, {"AI_API_KEY": "a", "NETRA_API_KEY": "n"}):
            self.assertEqual(model.api_key(), "a")


if __name__ == "__main__":
    unittest.main()
