import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tasks.local_auth import LocalAuthMiddleware, get_or_create_local_token, required_scope


def build_app():
    app = FastAPI()
    app.add_middleware(LocalAuthMiddleware)

    @app.get("/")
    def health():
        return {"status": "ok"}

    @app.get("/task_status")
    def status():
        return {"state": "idle"}

    @app.post("/task_simple")
    def task():
        return {"status": "ok"}

    @app.post("/pc_click")
    def pc():
        return {"status": "ok"}

    @app.get("/browser_bridge/next")
    def bridge():
        return {"status": "ok"}

    @app.get("/remote/v1/status")
    def remote():
        return {"status": "ok"}

    return app


class LocalAuthTests(unittest.TestCase):
    def client(self, **env):
        base = {
            "MYRA_AUTH_MODE": "enforce",
            "MYRA_LOCAL_TOKEN": "primary-test-token",
            "MYRA_READ_TOKEN": "read-test-token",
            "MYRA_EXECUTE_TOKEN": "execute-test-token",
        }
        base.update(env)
        patcher = mock.patch.dict(os.environ, base, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        return TestClient(build_app())

    def test_health_and_remote_keep_own_schemes_and_bridge_is_not_exempt(self):
        client = self.client()
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/browser_bridge/next").status_code, 401)
        self.assertEqual(client.get("/remote/v1/status").status_code, 200)

    def test_missing_and_wrong_token_are_rejected(self):
        client = self.client()
        self.assertEqual(client.get("/task_status").status_code, 401)
        self.assertEqual(
            client.get("/task_status", headers={"Authorization": "Bearer wrong"}).status_code,
            401,
        )

    def test_primary_token_has_all_scopes(self):
        client = self.client()
        headers = {"Authorization": "Bearer primary-test-token"}
        self.assertEqual(client.get("/task_status", headers=headers).status_code, 200)
        self.assertEqual(client.post("/task_simple", headers=headers).status_code, 200)
        self.assertEqual(client.post("/pc_click", headers=headers).status_code, 200)

    def test_read_token_cannot_execute_or_control_pc(self):
        client = self.client()
        headers = {"Authorization": "Bearer read-test-token"}
        self.assertEqual(client.get("/task_status", headers=headers).status_code, 200)
        self.assertEqual(client.post("/task_simple", headers=headers).status_code, 403)
        self.assertEqual(client.post("/pc_click", headers=headers).status_code, 403)

    def test_execute_token_can_read_and_execute_but_not_pc(self):
        client = self.client()
        headers = {"Authorization": "Bearer execute-test-token"}
        self.assertEqual(client.get("/task_status", headers=headers).status_code, 200)
        self.assertEqual(client.post("/task_simple", headers=headers).status_code, 200)
        self.assertEqual(client.post("/pc_click", headers=headers).status_code, 403)

    def test_warn_mode_accepts_but_enforce_is_default(self):
        client = self.client(MYRA_AUTH_MODE="warn")
        self.assertEqual(client.get("/task_status").status_code, 200)
        with mock.patch.dict(os.environ, {}, clear=True):
            from tasks.local_auth import auth_mode
            self.assertEqual(auth_mode(), "enforce")

    def test_token_file_is_created_outside_repo_and_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            token_file = Path(tmp) / "myra" / "local_token"
            env = {"MYRA_LOCAL_TOKEN": "", "MYRA_LOCAL_TOKEN_FILE": str(token_file)}
            with mock.patch.dict(os.environ, env, clear=False):
                first = get_or_create_local_token()
                second = get_or_create_local_token()
            self.assertEqual(first, second)
            self.assertGreaterEqual(len(first), 32)
            self.assertEqual(token_file.read_text(encoding="utf-8").strip(), first)

    def test_required_scope_mapping(self):
        self.assertEqual(required_scope("GET", "/anything"), "read")
        self.assertEqual(required_scope("POST", "/read_page"), "read")
        self.assertEqual(required_scope("POST", "/save_note"), "write")
        self.assertEqual(required_scope("POST", "/run_python"), "execute")
        self.assertEqual(required_scope("POST", "/pc_type"), "pc")


if __name__ == "__main__":
    unittest.main()
