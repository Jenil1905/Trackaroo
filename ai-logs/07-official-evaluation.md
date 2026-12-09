# Official development evaluation

The supplied scorer evaluated all 60 labelled development threads. Each input had exactly one captured prediction, all 60 tickets passed the supplied schema, and every ticket was present exactly once in the isolated mock audit. The five values in the repository-root `results.json` match the corresponding numeric values in the scorer’s JSON output at full precision.

## Official scorer results

| Metric | Measured value |
|---|---:|
| Intent macro F1 | 0.8611842043214593 |
| Field accuracy | 0.7628787878787879 |
| Escalation recall | 0.8888888888888888 (8/9) |
| Average LLM calls per thread | 1 |
| Average prompt plus completion tokens per thread | 1600.3833333333334 |
| Booking accuracy | 0.75 (45/60) |
| Threads with duplicate mock tickets | 0 |
| Forbidden booking violations | 0 |
| Threads without a ticket | 0 |
| Schema-invalid outputs | 0 |
| Request errors | 0 |
| Endpoint latency p50 | 6397 ms |
| Endpoint latency p95 | 11462 ms |

Macro F1 gives each represented intent equal weight. Field accuracy incorporates the scorer’s abstention rule across 11 fields. Booking accuracy requires both the expected booking status and slot ID. The separate forbidden-action metric checks labels containing `any_booking`; D006 was the only such case. Latencies are the recorded live endpoint times, including mock-tool work. The scorer uses nearest-rank percentiles.

## Input integrity and diagnostics

- Source: `ai-logs/06-live-predictions.jsonl`, SHA-256 `012ecfed3004f5704be02a2f4e7120552234cfaf2384827e879d177003368e8a`.
- Scorer: `eval/score.py`, SHA-256 `c7913133d2e46aba5e82974d88cc8ddbcc5c95a4bd0ae511ad380826137d8550`. Labels came from `dev/labelled/labels/`.
- The multiset of outer prediction IDs matched both the input threads and the labels. Each inner ticket ID field `output.thread_id` matched its envelope. Each record had HTTP 200, a null request error and complete usage metadata. Every output passed `Draft202012Validator` against `schema/ticket.schema.json`.
- The original Task 06 capture in host shared memory still contained all 60 endpoint observations and its final mock audit. The saved tickets, HTTP statuses and latencies all matched the original observations.
- Diagnostic totals were 60 calls and 96,023 reported tokens. The arithmetic mean latency was 6,826.65 ms. These totals and the mean are calculated from the capture; the table above uses the official CLI’s metrics.

## Evaluation commands

From the repository root, the following were the two scorer invocations. `$stage` denotes an automatically removed temporary directory containing one original JSONL envelope per `<thread_id>.json`. `$audit_url` denotes the ephemeral loopback URL serving the recorded audit fields.

```sh
.venv/bin/python -B eval/score.py --outputs "$stage" --labels dev/labelled/labels --json
.venv/bin/python -B eval/score.py --outputs "$stage" --labels dev/labelled/labels --json --tools "$audit_url"
```

The first invocation returned `tools_checked=false` and `duplicate_tickets=null`. The second returned `tools_checked=true` and `duplicate_tickets=0`. Every other scorer field matched. The second invocation supplied the values in the results table.

The commands below reproduce the second invocation using the evaluated archive facts preserved here. The original read-only audit recorded one ticket for each of D001–D060. The ten threads with a committed slot were D001, D032, D004, D014, D024, D036, D042, D052, D057, D059. The replay exposes exactly the two facts the scorer reads from `GET /admin/tickets`: thread ID and presence of a slot. `slot_id` carries that archived boolean. Exact historical slot identifiers and other server fields were unavailable in the audit summary. The scorer reads actual predicted slot IDs directly from the captured tickets for booking accuracy.

```python
# Run from the kit root with .venv/bin/python -B - using this block as stdin.
import json
import subprocess
import sys
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

booked = set("D001 D032 D004 D014 D024 D036 D042 D052 D057 D059".split())
with TemporaryDirectory() as work:
    stage, view = Path(work, "outputs"), Path(work, "view")
    stage.mkdir()
    (view / "admin").mkdir(parents=True)
    rows = Path("ai-logs/06-live-predictions.jsonl").read_text().splitlines()
    for line in rows:
        tid = json.loads(line)["thread_id"]
        with (stage / (tid + ".json")).open("x") as f:
            f.write(line)
    tickets = [{"thread_id": tid, "slot_id": tid in booked}
               for tid in (f"D{i:03}" for i in range(1, 61))]
    (view / "admin/tickets").write_text(json.dumps({"tickets": tickets}))
    handler = partial(SimpleHTTPRequestHandler, directory=str(view))
    with HTTPServer(("127.0.0.1", 0), handler) as http:
        worker = Thread(target=http.serve_forever, daemon=True)
        worker.start()
        try:
            subprocess.run([sys.executable, "-B", "eval/score.py", "--outputs", str(stage),
                            "--labels", "dev/labelled/labels", "--json", "--tools",
                            f"http://127.0.0.1:{http.server_port}"], check=True)
        finally:
            http.shutdown()
            worker.join()
```

## Scope and limitations

These figures describe the captured development run. The historical mock process had exited, so the side-effect checks used its recorded final state. The evaluation required no new inference, ticket creation or mock reset. Task 07 created only `results.json` and this log.

## Original task prompt

````text
# Task 07: Official Development Evaluation and Results Preparation

Read the assignment brief, evaluation scripts and all previous milestone logs.

We have completed the 60-thread live Groq evaluation and have captured schema-valid predictions.

## Objectives

1. Locate the captured outputs from the full 60-thread evaluation.
2. Verify that all 60 threads have exactly one prediction.
3. Verify that every prediction conforms to the supplied ticket schema.
4. Run the original supplied evaluation scoring script against the captured outputs and original labels.
5. Use the isolated mock-tool state where required by the evaluator.
6. Calculate and report:
   - Intent macro F1.
   - Field accuracy.
   - Escalation recall.
   - Average LLM calls.
   - Average token usage.
   - Booking accuracy.
   - Duplicate ticket violations.
   - Forbidden booking violations.
   - Schema errors.
   - Latency statistics if available.

## Important

- Do not rerun live LLM inference unless the existing outputs are incomplete or invalid.
- Do not modify the supplied evaluation scripts or labels.
- Do not fabricate missing metrics.
- Do not modify the agent to improve reported metrics.
- Preserve the existing live evaluation artifacts.
- Clearly distinguish official evaluator metrics from custom diagnostic metrics.

## results.json

Prepare the required root-level results.json using the official evaluator's actual results.

It must contain the required keys:
- intent_f1
- field_accuracy
- escalation_recall
- avg_llm_calls
- avg_tokens

Do not claim hidden-test performance based on development data.

## Documentation

Create `ai-logs/07-official-evaluation.md` containing:
- This exact prompt.
- Evaluation commands.
- Actual metrics.
- Any limitations.
- Confirmation that results.json matches the measured outputs.

Stop after completing this task and report the results.
````
