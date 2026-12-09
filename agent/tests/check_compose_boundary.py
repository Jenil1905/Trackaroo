"""Verify a clean Compose installation using new volumes and an ephemeral loopback port."""
import json
import os
import secrets
import subprocess
import uuid

import requests


def main() -> None:
    project = "trackaroo-boundary-" + uuid.uuid4().hex[:12]
    password = secrets.token_urlsafe(32)
    env = dict(os.environ, ADVISOR_USERNAME="test", ADVISOR_PASSWORD=password, AGENT_PORT="0",
               LLM_PROVIDER="", LLM_MODEL="", LLM_API_KEY="", ADVISOR_IMPORT_HISTORY="0",
               FAILURE_RATE="0", MIN_DELAY_MS="0", MAX_DELAY_MS="0")
    compose = ["docker", "compose", "--env-file", os.devnull, "-p", project]

    def run(*args):
        return subprocess.check_output(args, text=True, env=env).strip()

    def internal(method, path, body=None, headers=None):
        # Execute as an agent-network client. Port 8081 is never bound on the host.
        source = ("import httpx,json,sys; r=httpx.request(sys.argv[1], 'http://mock-tools:8081'+sys.argv[2],"
                  "json=json.loads(sys.argv[3]),headers=json.loads(sys.argv[4]));print(json.dumps([r.status_code,r.json()]))")
        return json.loads(run(*compose, "exec", "-T", "agent", "python", "-c", source, method, path,
                              json.dumps(body), json.dumps(headers or {})))

    try:
        run(*compose, "up", "--build", "--wait", "-d")
        mock = run(*compose, "ps", "-q", "mock-tools")
        assert not run("docker", "port", mock)
        network, = json.loads(run("docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", mock))
        assert run("docker", "network", "inspect", "--format", "{{.Internal}}", network) == "true"
        mock_ip = json.loads(run("docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", mock))[network]["IPAddress"]
        probe = ("import socket,sys; s=socket.socket();s.settimeout(2);"
                 "sys.exit(s.connect_ex((sys.argv[1],8081)) == 0)")
        run("docker", "run", "--rm", "--network", project + "_default", project + "-agent",
            "python", "-c", probe, mock_ip)
        binding = run(*compose, "port", "agent", "8000")
        assert binding.startswith("127.0.0.1:")
        base = "http://" + binding
        assert requests.get(base + "/", timeout=5).status_code == 200
        assert requests.get(base + "/app", timeout=5).status_code == 401
        assert requests.get(base + "/app", auth=("test", password), timeout=5).status_code == 200
        assert requests.get(base + "/admin/tickets", auth=("test", password), timeout=5).status_code == 404
        assert internal("GET", "/health") == [200, {"status": "ok"}]

        lookup = "/slot_availability?date=2027-01-14&window=morning"
        original = internal("GET", lookup)[1]["remaining"]
        key = {"Idempotency-Key": "compose-test-receipt"}
        body = {"thread_id": "compose-check", "slot_id": "S0114M"}
        assert internal("POST", "/create_ticket", body, {**key, "X-Test-Force-Fail": "after"})[0] == 503
        run(*compose, "up", "-d", "--no-deps", "--force-recreate", "--wait", "mock-tools")
        code, receipt = internal("POST", "/create_ticket", body, key)
        assert code == 200 and receipt == {"ticket_id": "T00001", "slot_id": "S0114M",
                                            "status": "booked", "idempotent_replay": True}
        assert internal("GET", lookup)[1]["remaining"] == original - 1
        assert internal("GET", "/admin/tickets")[1]["count"] == 1
        print("Only the loopback agent port was published. The private mock was healthy from the agent.")
        print("Force-recreated the mock after committed 503. One receipt, one ticket and one reserved slot survived.")
    finally:
        run(*compose, "down", "-v", "--rmi", "local")


if __name__ == "__main__":
    main()
