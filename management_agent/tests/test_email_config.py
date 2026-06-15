import tempfile
import unittest
from pathlib import Path

from app.email_config import load_netease_email_config, normalize_netease_email_config


class EmailConfigTests(unittest.TestCase):
    def test_normalizes_common_credential_keys(self):
        config = normalize_netease_email_config(
            {
                "email": "user@163.com",
                "key": "secret",
                "mailbox": "INBOX",
            }
        )

        self.assertEqual(config["email_address"], "user@163.com")
        self.assertEqual(config["auth_code"], "secret")
        self.assertEqual(config["mailbox"], "INBOX")

    def test_loads_json_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "netease_email.json"
            path.write_text(
                '{"email_address":"user@163.com","auth_code":"secret"}',
                encoding="utf-8",
            )

            config = load_netease_email_config(path)

        self.assertEqual(config["email_address"], "user@163.com")
        self.assertEqual(config["auth_code"], "secret")

    def test_loads_key_value_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "netease_email.json"
            path.write_text("email=user@163.com\nkey=secret\n", encoding="utf-8")

            config = load_netease_email_config(path)

        self.assertEqual(config["email_address"], "user@163.com")
        self.assertEqual(config["auth_code"], "secret")


if __name__ == "__main__":
    unittest.main()
