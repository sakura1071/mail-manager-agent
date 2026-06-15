import tempfile
import unittest
from pathlib import Path

from app.llm_client import LLMClient, parse_json_content


class LLMClientTests(unittest.TestCase):
    def test_loads_openai_compatible_env(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / ".env"
            path.write_text(
                "OPENAI_API_KEY=test-key\n"
                "OPENAI_BASE_URL=https://example.com/api/v3\n",
                encoding="utf-8",
            )

            client = LLMClient.from_env(path)

        self.assertTrue(client.is_configured)
        self.assertEqual(client.config.model, "doubao-seed-2-0-lite-260215")
        self.assertEqual(client.config.timeout_seconds, 120)

    def test_loads_timeout_from_env(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / ".env"
            path.write_text(
                "OPENAI_API_KEY=test-key\n"
                "OPENAI_BASE_URL=https://example.com/api/v3\n"
                "LLM_TIMEOUT_SECONDS=180\n",
                encoding="utf-8",
            )

            client = LLMClient.from_env(path)

        self.assertEqual(client.config.timeout_seconds, 180)

    def test_parse_json_content_accepts_markdown_fence(self):
        parsed = parse_json_content('```json\n{"ok": true}\n```')

        self.assertEqual(parsed, {"ok": True})


if __name__ == "__main__":
    unittest.main()
