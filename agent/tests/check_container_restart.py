"""Run from the repo root after building trackaroo12-check-agent. Uses a fresh bind mount."""

import base64
import secrets
import json
import os
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


PASSWORD = secrets.token_urlsafe(32)
AUTH = "Basic " + base64.b64encode(("check:" + PASSWORD).encode()).decode()


def docker(*args: str) -> str:
    return subprocess.check_output(["docker", *args], text=True).strip()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="trackaroo-restart-") as directory:
        container = docker(
            "run", "-d", "--pull=never", "--publish", "127.0.0.1::8000",
            "-e", "ADVISOR_USERNAME=check", "-e", "ADVISOR_PASSWORD=" + PASSWORD,
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--mount", f"type=bind,src={directory},dst=/data",
            "-e", "ADVISOR_DB_PATH=/data/advisor.sqlite3", "-e", "ADVISOR_IMPORT_HISTORY=1",
            os.getenv("AGENT_IMAGE", "trackaroo12-check-agent"),
        )
        try:
            def ready() -> str:
                base = "http://" + docker("port", container, "8000/tcp")
                for _ in range(100):
                    try:
                        with urlopen(base + "/health", timeout=1) as response:
                            if response.status == 200:
                                return base
                    except (URLError, ConnectionError):
                        time.sleep(0.1)
                raise AssertionError("Container failed to become healthy")

            base = ready()

            def api(path: str, payload: dict | None = None):
                request = Request(base + path)
                if payload:
                    request = Request(base + path, method="PATCH", data=json.dumps(payload).encode(),
                                      headers={"Content-Type": "application/json"})
                request.add_header("Authorization", AUTH)
                with urlopen(request, timeout=5) as response:
                    return json.load(response)

            def pages() -> None:
                for path, marker in [("/", b"/app"), ("/app", b"Request queue")]:
                    with urlopen(Request(base + path, headers={"Authorization": AUTH}), timeout=5) as response:
                        assert response.status == 200 and marker in response.read()

            pages()
            rows = api("/api/advisor/requests")
            row = next(r for r in rows if r["booking"]["status"] == "awaiting_customer")
            path = f"/api/advisor/requests/{row['id']}"
            for action in ("review_booking", "resolved"):
                row = api(path, {"action": action, "version": row["version"]})
            assert row["booking_reviewed"] and row["status"] == "resolved"
            assert row["booking"]["status"] == "awaiting_customer"
            expected = api("/api/advisor/summary")
            assert expected["completed"] == 1 and expected["total"] == len(rows)
            docker("restart", container)
            base = ready()
            pages()
            assert api(path) == row
            assert api("/api/advisor/summary") == expected
            assert len(api("/api/advisor/requests")) == len(rows)
            print(f"Restart passed: {len(rows)} records; {row['thread_id']} retained its conversation, ticket, "
                  f"review, resolved status and version {row['version']}. Both pages returned HTTP 200.")
        finally:
            docker("rm", "-f", container)


if __name__ == "__main__":
    main()
