"""Keep the public product page, its shipped assets and the service desk reachable."""

import shutil
import stat
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

from fastapi.testclient import TestClient

from agent.api import app
from agent.tests.advisor_auth import credentials


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []
        self.assets = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.add(values["id"])
        if tag == "a":
            self.links.append(values["href"])
        elif tag == "img":
            self.assets.add(values["src"])
        elif tag == "link":
            self.assets.add(values["href"])


def test_product_page_links_and_static_assets():
    with TestClient(app, follow_redirects=False) as client:
        page = client.get("/")
        assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
        assert client.get("/favicon.ico").headers["content-type"] == "image/svg+xml"
        assert "www-authenticate" not in page.headers and "Open Desk" in page.text
        assert "When your browser asks you to sign in" in page.text
        assert "advisor username and password saved during setup in your local <code>.env</code>" in page.text
        links = PageLinks()
        links.feed(page.text)
        assert {"#features", "#workflow", "#preview", "/app"} <= set(links.links)
        for href in set(links.links):
            if href.startswith("#"):
                assert href[1:] in links.ids
            elif href != "/app":
                assert client.get(href).status_code == 200
        for url in links.assets:
            response = client.get(url)
            assert response.status_code == 200
            assert not response.headers["content-type"].startswith("text/html")
            assert "www-authenticate" not in response.headers
        challenge = client.get("/app")
        assert challenge.status_code == 401 and challenge.headers["www-authenticate"].startswith("Basic ")
        assert client.get("/api/advisor/summary").status_code == 401
        cockpit = client.get("/app", auth=credentials())
        assert cockpit.status_code == 200 and "Request queue" in cockpit.text


def test_first_run_setup_keeps_credentials_private_and_preserves_existing_env(tmp_path):
    source = Path(__file__).resolve().parents[2] / "demo/setup_env.py"
    target = tmp_path / "demo" / source.name
    target.parent.mkdir()
    shutil.copyfile(source, target)
    env = tmp_path / ".env"
    run = subprocess.run([sys.executable, target], check=True, capture_output=True, text=True)
    values = dict(line.split("=", 1) for line in env.read_text().splitlines())
    assert values["ADVISOR_USERNAME"] and len(values["ADVISOR_PASSWORD"]) >= 32
    assert values["ADVISOR_PASSWORD"] not in run.stdout + run.stderr
    if sys.platform != "win32":
        assert stat.S_IMODE(env.stat().st_mode) == 0o600
    env.write_text(env.read_text() + "OTHER_SETTING=keep\n")
    original = env.read_bytes()
    subprocess.run([sys.executable, target], check=True, capture_output=True)
    assert env.read_bytes() == original
