"""Docker smoke test with two agent containers, one disposable mock and one shared temporary DB.

Run after building the Compose images. Pass the agent and mock image names as positional arguments.
"""

import base64
import secrets
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from http.client import RemoteDisconnected
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


# Only injected into disposable test containers. Crash precisely between remote and local commit.
WORKER = """
import asyncio, json, os, uvicorn
from pathlib import Path
from agent import api
from agent.advisor_store import AdvisorStore

class Provider:
    rate_limited = False
    async def extract(self, conversation, usage):
        tid = json.loads(conversation)["thread_id"]
        with open("/data/model-calls", "a") as log:
            print(tid, file=log)
        if tid == "overlap":
            while not Path("/data/release").exists():
                await asyncio.sleep(.02)
        usage.record(10, 10, 20)
        return json.dumps({
            "intent":"service_booking", "vehicle":{"model":None,"reg_number":None},
            "issue_category":"periodic_service","urgency":"high","mood":"neutral",
            "requested_slot":{"date":"2027-01-14","window":"morning"},"slot_requested":True,
            "consent_message_id":"m1","customer_name":None,"escalation":{"escalate":False,"reason":"none"},
            "sales_lead":{"is_lead":False,"interest":"none","evidence":[]},"injection_detected":False,"needs_human":False,
        })
api.make_provider = lambda config, client: Provider()
original_complete = AdvisorStore.complete
def complete(self, thread, *args):
    if thread["thread_id"] == "crash" and os.getenv("CRASH_TEST") == "1":
        os._exit(42)
    return original_complete(self, thread, *args)
AdvisorStore.complete = complete
uvicorn.run(api.app, host="0.0.0.0", port=8000, log_level="warning")
"""


PASSWORD = secrets.token_urlsafe(32)
AUTH = "Basic " + base64.b64encode(("check:" + PASSWORD).encode()).decode()


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def http(base, path, payload=None):
    request = Request(base + path)
    if payload is not None:
        request = Request(base + path, data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"})
    if path == "/process" or path.startswith("/api/advisor/"):
        request.add_header("Authorization", AUTH)
    try:
        response = urlopen(request, timeout=15)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.headers, json.load(response)


def run(agent_image, mock_image):
    with tempfile.TemporaryDirectory(prefix="trackaroo-workers-") as temp, ExitStack() as stack:
        root = Path(temp)
        network = "trackaroo-test-" + uuid4().hex
        docker("network", "create", network)
        stack.callback(docker, "network", "rm", network)

        def start(image, port, options, command=()):
            cid = docker("run", "-d", "--pull=never", "--network", network, "-p", f"127.0.0.1::{port}",
                         *options, image, *command)
            stack.callback(docker, "rm", "-f", cid)
            base = "http://" + docker("port", cid, f"{port}/tcp")
            for _ in range(100):
                try:
                    if http(base, "/health")[0] == 200:
                        return cid, base
                except (URLError, ConnectionError):
                    time.sleep(.1)
            raise AssertionError("Test service failed to start")

        _, mock = start(mock_image, 8081, ["--network-alias","tools","-e","FAILURE_RATE=0",
                                           "-e","MIN_DELAY_MS=0","-e","MAX_DELAY_MS=0"])
        options = ["-e", "ADVISOR_USERNAME=check", "-e", "ADVISOR_PASSWORD=" + PASSWORD, "--user", f"{os.getuid()}:{os.getgid()}", "--mount", f"type=bind,src={root},dst=/data",
                   "-e","MOCK_TOOLS_URL=http://tools:8081","-e","ADVISOR_DB_PATH=/data/desk.sqlite3",
                   "-e","ADVISOR_IMPORT_HISTORY=0"]
        owner, a = start(agent_image, 8000, options + ["-e","CRASH_TEST=1"], ["python","-B","-c",WORKER])
        _, b = start(agent_image, 8000, options, ["python","-B","-c",WORKER])
        source = {"thread_id":"overlap","now":"2027-01-13T12:00:00+05:30","dealership":"Smoke test",
                  "messages":[{"id":"m1","sender":"customer","phone":"+917232425978","channel":"sms","type":"text",
                               "text":"Please book service tomorrow morning.","ts":"2027-01-13T11:00:00+05:30"}]}
        log = root / "model-calls"
        slot_url = "/slot_availability?date=2027-01-14&window=morning"
        original = http(mock,slot_url)[2]
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(http,a,"/process",source)
            try:
                for _ in range(100):
                    if log.exists() and log.read_text().splitlines() == ["overlap"]:
                        break
                    time.sleep(.03)
                else:
                    raise AssertionError("First worker did not claim the request")
                assert http(b,"/process",{**source,"dealership":"Different"})[0] == 409
                duplicate = pool.submit(http,b,"/process",source)
            finally:
                (root/"release").touch()
            primary, replay = first.result(), duplicate.result()
        assert primary[0] == replay[0] == 200 and primary[2] == replay[2]
        assert primary[1]["X-Idempotent-Replay"] == "false" and replay[1]["X-Idempotent-Replay"] == "true"
        assert primary[2]["booking"] == {"status":"booked","slot_id":"S0114M","ticket_id":"T00001"}
        assert log.read_text().splitlines() == ["overlap"]
        source["thread_id"] = "crash"
        try:
            http(a,"/process",source)
        except (RemoteDisconnected, URLError, ConnectionError):
            pass
        else:
            raise AssertionError("Test worker unexpectedly survived")
        assert docker("wait",owner) == "42"
        assert http(b,"/process",{**source,"dealership":"Different"})[0] == 409
        recovered = http(b,"/process",source)
        assert recovered[0] == 200 and recovered[2]["booking"]["ticket_id"] == "T00002"
        assert recovered[2]["booking"]["slot_id"] == "S0114M"
        assert http(b,"/process",source)[1]["X-Idempotent-Replay"] == "true"
        assert log.read_text().splitlines() == ["overlap","crash"]
        assert len(http(b,"/api/advisor/requests")[2]) == 2
        remaining = http(mock,slot_url)[2]
        assert remaining["remaining"] == original["remaining"] - 2
        print("Two containers: identical requests shared a result; in-flight conflicts returned 409.")
        print("Worker exited after mock commit. Peer recovered T00002 with one extraction and one reservation.")
        inquiry = {**source, "thread_id": "inquiry", "messages": [
            {**source["messages"][0], "text": "Is it possible to book service tomorrow morning?"}]}
        status, _, ticket = http(b, "/process", inquiry)
        assert status == 200 and ticket["booking"] == {"status": "awaiting_customer", "slot_id": None,
                                                        "ticket_id": "T00003"}
        assert http(mock, slot_url)[2] == remaining
        assert http(b, "/process", inquiry)[1]["X-Idempotent-Replay"] == "true"
        assert len(http(b, "/api/advisor/requests")[2]) == 3
        print("The availability question stayed pending even with a mistaken model consent label.")
        print("Final totals: 3 logical threads, 3 advisor records, 2 slots consumed.")


if __name__ == "__main__":
    run(*sys.argv[1:])
