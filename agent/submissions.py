"""Coordinate /process across workers sharing the local SQLite volume."""

import asyncio
import fcntl
import hashlib
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from starlette.concurrency import run_in_threadpool

from .advisor_store import AdvisorStore
from .dealership import TicketPlan, issue_ticket
from .llm import LLMProvider
from .models import fingerprint, validate_ticket
from .orchestration import ThreadUsage, prepare_thread
from .tools import MockToolClient, ToolError


class SubmissionPending(Exception):
    """The same request can safely resume with the same thread ID."""


@dataclass
class ProcessResult:
    ticket: dict
    usage_status: str
    replay: bool


@asynccontextmanager
async def worker_lock(database: Path, thread_id: str) -> AsyncIterator[None]:
    # Kernel locks release on close/process death. Stripes bound the number of persistent lock files.
    # Never unlink a live lock file: two workers could otherwise lock different inodes for the same ID.
    directory = database.resolve().with_suffix(database.suffix + ".locks")
    directory.mkdir(mode=0o700, exist_ok=True)
    stripe = hashlib.sha256(thread_id.encode()).hexdigest()[:2]
    fd = os.open(directory / stripe, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 90
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if loop.time() >= deadline:
                    raise SubmissionPending
                await asyncio.sleep(0.05)
        yield
    finally:
        os.close(fd)


async def process_once(thread: dict, store: AdvisorStore, provider: LLMProvider | None,
                       tools: MockToolClient) -> ProcessResult:
    tid, digest = thread["thread_id"], fingerprint(thread)
    state = await run_in_threadpool(store.claim, tid, digest)
    if state.ticket is not None:
        return ProcessResult(validate_ticket(state.ticket), state.usage_status, True)

    async with worker_lock(store.path, tid):
        # Another worker may have completed or checkpointed between reserving the ID and taking the lock.
        state = await run_in_threadpool(store.claim, tid, digest)
        if state.ticket is not None:
            return ProcessResult(validate_ticket(state.ticket), state.usage_status, True)

        usage_status = state.usage_status

        async def checkpoint(plan: TicketPlan) -> None:
            await run_in_threadpool(store.checkpoint, tid, digest, asdict(plan), usage_status)

        if state.plan is None:
            usage = ThreadUsage()
            plan = await prepare_thread(thread, provider, usage, tools)
            validate_ticket(plan.ticket)
            usage_status = "complete" if usage.complete else "partial"
            await checkpoint(plan)
        else:
            plan = TicketPlan(**state.plan)

        try:
            await issue_ticket(plan, tools, checkpoint)
        except ToolError as exc:
            # No 200 until the mock confirms. The next identical request resumes this exact plan and key.
            raise SubmissionPending from exc
        validate_ticket(plan.ticket)
        await run_in_threadpool(store.complete, thread, digest, plan.ticket, plan.name, usage_status)
        return ProcessResult(plan.ticket, usage_status, False)
