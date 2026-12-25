"""The agent: which step runs when, how it pauses for a person, and how it continues."""

import asyncio
import logging
from collections import defaultdict
from pathlib import Path

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command
from pymongo.errors import PyMongoError

from app.agent.nodes import Nodes, Reader, State, StepFailed
from app.db import Database
from app.errors import AppError, not_found, out_of_date

log = logging.getLogger("invoice_agent.agent")


def after_self_check(state: State) -> str:
    return "read_invoice" if state["recheck_fields"] else "check_gst"


def after_review(state: State) -> str:
    return "save_edit" if state["decision"]["action"] == "edit" else "finalize"


def after_edit(state: State) -> str:
    return "check_gst" if state["outcome"] == "ok" else "human_review"


def after_finalize(state: State) -> str:
    return END if state["outcome"] == "ok" else "human_review"


def build_graph(nodes: Nodes, checkpointer: BaseCheckpointSaver):
    graph = StateGraph(State)
    for name in (
        "check_file",
        "read_invoice",
        "self_check",
        "check_gst",
        "check_duplicates",
        "human_review",
        "save_edit",
        "finalize",
    ):
        graph.add_node(name, getattr(nodes, name))

    graph.add_edge(START, "check_file")
    graph.add_edge("check_file", "read_invoice")
    graph.add_edge("read_invoice", "self_check")
    graph.add_conditional_edges("self_check", after_self_check, ["read_invoice", "check_gst"])
    graph.add_edge("check_gst", "check_duplicates")
    graph.add_edge("check_duplicates", "human_review")
    graph.add_conditional_edges("human_review", after_review, ["save_edit", "finalize"])
    graph.add_conditional_edges("save_edit", after_edit, ["check_gst", "human_review"])
    graph.add_conditional_edges("finalize", after_finalize, ["human_review", END])
    return graph.compile(checkpointer=checkpointer)


REFUSALS = {
    "REASON_REQUIRED": (422, "Please write a reason."),
    "NEW_PROBLEMS": (409, "A new problem was found. Please look at it before approving."),
}


class InvoiceAgent:
    """Runs the graph. Each invoice is one LangGraph thread with the invoice's own ID."""

    def __init__(
        self, db: Database, reader: Reader, uploads: Path, checkpointer: BaseCheckpointSaver
    ):
        self.db = db
        self.nodes = Nodes(db, reader, uploads)
        self.graph = build_graph(self.nodes, checkpointer)
        self._tasks: dict[str, asyncio.Task] = {}
        # One invoice is only ever worked on by one request at a time.
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    @staticmethod
    def _config(invoice_id: str) -> dict:
        return {"configurable": {"thread_id": invoice_id}}

    async def _invoke(self, invoice_id: str, graph_input) -> dict:
        # "sync" saves the agent's state after every step, before the next one starts.
        return await self.graph.ainvoke(graph_input, self._config(invoice_id), durability="sync")

    # --- Reading in the background ---

    def start(self, invoice_id: str) -> None:
        self._in_background(invoice_id, {"invoice_id": invoice_id})

    async def retry(self, invoice_id: str) -> None:
        """Continue from the step that failed. Finished steps are not paid for twice."""
        if not await self.db.start_retry(invoice_id):
            if await self.db.get(invoice_id) is None:
                raise not_found()
            raise AppError(409, "NOT_FAILED", "Only a failed invoice can be retried.")
        saved = await self.graph.aget_state(self._config(invoice_id))
        self._in_background(invoice_id, None if saved.next else {"invoice_id": invoice_id})

    async def _read(self, invoice_id: str, graph_input: dict | None) -> None:
        async with self._locks[invoice_id]:
            try:
                await self._invoke(invoice_id, graph_input)
                await self.db.mark_ready(invoice_id)
            except StepFailed:
                pass  # the reason is already saved on the invoice
            except Exception as error:
                log.error("The agent stopped: %s", type(error).__name__)
                await self._give_up(invoice_id)

    async def _give_up(self, invoice_id: str) -> None:
        """Mark the invoice as failed. Keeps trying, because the database itself may be away."""
        for wait in (5, 15, 60, None):
            try:
                await self.db.mark_failed(invoice_id, "Something went wrong. Please retry.")
                return
            except PyMongoError:
                if wait is None:
                    log.error("Could not save the failure. A restart will mark it as failed.")
                    return
                await asyncio.sleep(wait)

    def _in_background(self, invoice_id: str, graph_input: dict | None) -> None:
        task = asyncio.create_task(self._read(invoice_id, graph_input))
        self._tasks[invoice_id] = task  # keeps the task alive until it finishes
        task.add_done_callback(lambda _: self._tasks.pop(invoice_id, None))

    async def wait_for(self, invoice_id: str) -> None:
        if task := self._tasks.get(invoice_id):
            await asyncio.wait([task])

    async def wait_until_idle(self) -> None:
        while self._tasks:
            await asyncio.wait(list(self._tasks.values()))

    # --- Continuing after a person decides ---

    async def decide(self, invoice_id: str, decision: dict) -> None:
        """Wake the paused agent with a decision: edit, approve or reject."""
        async with self._locks[invoice_id]:
            invoice = await self.db.get(invoice_id)
            if invoice is None:
                raise not_found()
            if invoice["status"] != "needs_review" or invoice["version"] != decision["version"]:
                raise out_of_date()

            config = self._config(invoice_id)
            saved = await self.graph.aget_state(config)
            try:
                if saved.interrupts:
                    result = await self._invoke(invoice_id, Command(resume=decision))
                else:
                    # An earlier decision was cut off, for example by a lost connection. Replace
                    # it with this one, as if the person had just answered.
                    await self.graph.aupdate_state(
                        config, {"decision": decision, "outcome": ""}, as_node="human_review"
                    )
                    result = await self._invoke(invoice_id, None)
            except StepFailed as error:
                raise AppError(500, "STEP_FAILED", str(error)) from None

            outcome = result["outcome"]
            if outcome == "VERSION_CONFLICT":
                raise out_of_date()
            if outcome != "ok":
                status, message = REFUSALS[outcome]
                raise AppError(status, outcome, message)
