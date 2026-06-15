import importlib.util
import unittest


@unittest.skipIf(importlib.util.find_spec("fastapi") is None, "fastapi not installed")
class ApiTests(unittest.TestCase):
    def test_health_endpoint(self):
        from fastapi.testclient import TestClient

        from app.main import app

        client = TestClient(app)
        response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_frontend_index_served(self):
        from fastapi.testclient import TestClient

        from app.main import app

        client = TestClient(app)
        response = client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Management Agent", response.text)
        self.assertIn("/assets/app.js", response.text)

    def test_download_file_limited_to_data_dir(self):
        import tempfile
        from pathlib import Path

        from fastapi.testclient import TestClient

        import app.main as main_module
        from app.main import app

        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir) / "data"
            data_dir.mkdir()
            report = data_dir / "report.txt"
            report.write_text("ok", encoding="utf-8")
            outside = Path(temp_dir) / "outside.txt"
            outside.write_text("no", encoding="utf-8")

            original_data_dir = main_module.DATA_DIR
            main_module.DATA_DIR = data_dir
            try:
                client = TestClient(app)
                ok_response = client.get("/files/download", params={"path": str(report)})
                forbidden_response = client.get("/files/download", params={"path": str(outside)})
            finally:
                main_module.DATA_DIR = original_data_dir

        self.assertEqual(ok_response.status_code, 200)
        self.assertEqual(ok_response.text, "ok")
        self.assertEqual(forbidden_response.status_code, 403)

    def test_163_mail_endpoint_requires_secret(self):
        from fastapi.testclient import TestClient

        import app.main as main_module
        from app.main import app

        client = TestClient(app)
        original_loader = main_module.load_netease_email_config
        main_module.load_netease_email_config = lambda: {}
        try:
            response = client.post(
                "/run/163-mail",
                json={"email_address": "user@163.com"},
            )
        finally:
            main_module.load_netease_email_config = original_loader

        self.assertEqual(response.status_code, 400)
        self.assertIn("password/auth_code/key", response.json()["detail"])

    def test_clear_memory_endpoint(self):
        import tempfile
        from pathlib import Path

        from fastapi.testclient import TestClient

        import app.main as main_module
        from app.memory import MemoryStore
        from app.main import app

        with tempfile.TemporaryDirectory() as temp_dir:
            memory = MemoryStore(Path(temp_dir) / "memory.json")
            memory.update_preferences({"default_owner": "alice"})
            memory.mark_messages_processed(["m1"])
            memory.add_task_history([{"task_id": "t1"}])
            memory.add_summary({"date": "2026-06-13"})

            original_store = main_module.MemoryStore
            main_module.MemoryStore = lambda: memory
            try:
                client = TestClient(app)
                response = client.post("/memory/clear", json={})
            finally:
                main_module.MemoryStore = original_store

            loaded = memory.load()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["after"]["processed_message_ids"], 0)
        self.assertEqual(loaded["task_history"], [])
        self.assertEqual(loaded["preferences"]["default_owner"], "alice")


if __name__ == "__main__":
    unittest.main()
