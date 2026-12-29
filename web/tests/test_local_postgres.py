"""Mode boundaries should not depend on a running cloud project."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_policy import env  # noqa: F401 - registers the shared pytest fixture

# Load backend modules only after the isolated test environment is configured.
pytestmark = pytest.mark.usefixtures("env")


def test_local_database_does_not_change_file_storage(monkeypatch):
    from backend import chatbot, cloud

    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", True)
    monkeypatch.setattr(chatbot, "_dotenv_value", lambda name: "do-not-use")
    assert cloud.postgres() and not cloud.remote_storage()
    assert chatbot._setting("PPA_UNUSED_LOCAL_TEST_KEY") == ""


def test_local_server_scope(monkeypatch):
    from backend import cloud
    from backend.policy import WebPolicy

    monkeypatch.setattr("backend.policy.DEMO", False)

    monkeypatch.setattr(cloud, "LOCAL_POSTGRES", True)
    monkeypatch.setenv("PPA_LAN_HOSTS", "192.168.12.5")
    monkeypatch.setenv("PPA_LOCAL_NETWORK", "192.168.12.0/24")
    app = FastAPI()
    app.add_middleware(WebPolicy)

    @app.get("/{path:path}")
    def ok(path: str):
        return True

    def status(ip, path="/", scheme="https", host="192.168.12.5"):
        with TestClient(
            app, client=(ip, 8080), base_url=f"{scheme}://{host}:8715"
        ) as c:
            return c.get(path).status_code

    assert status("192.168.12.17") == 200
    assert status("192.168.13.17") == 403
    assert status("192.168.12.17", scheme="http") == 403
    assert status("192.168.12.17", host="127.0.0.1") == 403
    assert status("192.168.12.17", path="/api/admin/qa-login/1") == 403
    assert status("127.0.0.1", "/members", "http", "127.0.0.1") == 200
