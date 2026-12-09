import pytest
from fastapi.testclient import TestClient

from agent.api import app
from agent.tests.advisor_auth import credentials


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/app"), ("GET", "/app/assets/index.html"), ("GET", "/app/assets/cockpit.js"),
    ("GET", "/api/advisor/summary?workspace=true&view=sales"),
    ("GET", "/api/advisor/summary?workspace=true&view=attention"),
    ("GET", "/api/advisor/requests"), ("GET", "/api/advisor/requests/1"),
    ("PATCH", "/api/advisor/requests/1"), ("POST", "/process"), ("GET", "/docs"),
])
def test_private_boundary(method, path):
    with TestClient(app) as client:
        for headers in ({}, {"Authorization": "Basic !!!"}, {"Authorization": "Bearer rejected"}):
            response = client.request(method, path, headers=headers)
            assert response.status_code == 401
            assert response.headers["www-authenticate"].startswith("Basic ")
            assert response.headers["cache-control"] == "no-store"
        assert client.request(method, path, auth=("invalid", "invalid")).status_code == 401


def test_public_site_and_fail_closed(monkeypatch):
    with TestClient(app) as client:
        assert all(client.get(path).status_code == 200 for path in
                   ["/", "/health", "/product-assets/site.css", "/product-assets/queue.webp"])
        user, password = credentials()
        assert client.get("/app", params={"username": user, "password": "ignored"}).status_code == 401
        assert client.get("/api/advisor/requests", auth=(user, password)).json() == []
        monkeypatch.delenv("ADVISOR_PASSWORD")
        assert client.get("/app", auth=(user, password)).status_code == 401


def test_workflow_updates_require_authentication(monkeypatch):
    monkeypatch.setenv("ADVISOR_IMPORT_HISTORY", "1")
    with TestClient(app) as client:
        auth = credentials()
        path = "/api/advisor/requests/1"
        response = client.get(path, auth=auth)
        assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
        assert response.headers["x-frame-options"] == "DENY"
        original = response.json()
        for action in ("review_booking", "follow_up", "resolved", "in_progress"):
            body = {"action": action, "version": original["version"]}
            assert client.patch(path, json=body).status_code == 401
            assert client.patch(path, json=body, auth=auth, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert client.get(path, auth=auth).json() == original
        assert client.patch(path, json={"action": "resolved", "version": original["version"]}, auth=auth).json()["status"] == "resolved"
