#!/usr/bin/env python3
"""
Thin WorkerManager conductor (refactored to be a thin conductor).

Uses projection for O(1) lookups, schedules retries with backoff, supports graceful shutdown,
and dispatches to route-specific executors. Registers internal PayoutExecutor for route "payout".
"""
import asyncio
import logging
from typing import Dict, Any, Optional
from ..ledger import Ledger
from .decision_engine import decide_next_action, short_history
from .execution_router import ExecutorBase, SimpleExecutor
from .recovery_engine import handle_failure
from ..projection import Projection
import time
from settlement.ledger import record_execution_receipt

# Import local executor mapping
from ..execution.payout_executor import PayoutExecutor

logger = logging.getLogger(__name__)


class WorkerManager:
    def __init__(self, ledger: Ledger, executor: Optional[ExecutorBase] = None):
        self.ledger = ledger
        self.default_executor = executor or SimpleExecutor()
        # allow a mapping for route->executor
        self.executors: Dict[str, ExecutorBase] = {}
        self.executors["payout"] = PayoutExecutor()
        self.queue: asyncio.Queue = asyncio.Queue()
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._shutdown = False
        # attach a projection for O(1) lookups
        if getattr(self.ledger, "_projection", None) is None:
            self.projection = Projection(self.ledger)
            # full rebuild at startup
            self.projection.rebuild(self.ledger.read_all_raw())
            self.ledger.set_projection(self.projection)
        else:
            self.projection = getattr(self.ledger, "_projection")
        # track scheduled timers to cancel on shutdown
        self._scheduled_handles = set()

    async def start(self):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self, drain_timeout: float = 5.0):
        # signal shutdown; stop accepting new items
        self._shutdown = True
        # wait for queue to be processed with timeout (graceful drain)
        try:
            await asyncio.wait_for(self.queue.join(), timeout=drain_timeout)
        except asyncio.TimeoutError:
            # timed out draining; cancel worker loop
            pass
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        # cancel any scheduled requeue handles
        for h in list(self._scheduled_handles):
            try:
                h.cancel()
            except Exception:
                pass
        self._scheduled_handles.clear()

    async def _loop(self):
        while self._running:
            try:
                item = await self.queue.get()
                try:
                    task_id = item["task_id"]
                    file_uri = item["file_uri"]
                    route = item["route"]
                    file_hash = item.get("file_hash", "")
                    projection = self.projection.get(task_id) or {}
                    events = [
                        event for event in self.ledger.read_all_raw()
                        if event.get("task_id") == task_id
                    ]
                    action = decide_next_action(projection, events).get("action")

                    if action in {"drop", "noop"}:
                        continue
                    if action != "execute":
                        logger.warning("Ignoring unknown worker action %r for task %s", action, task_id)
                        continue

                    try:
                        executor = self.executors.get(route, self.default_executor)
                        result = await executor.run(task_id, file_uri, route, self.ledger)
                        if route == "payout":
                            receipt = result.get("receipt")
                            if not isinstance(receipt, dict):
                                raise ValueError("Payout executor returned no receipt")
                            await asyncio.to_thread(
                                record_execution_receipt,
                                task_id,
                                receipt,
                            )
                    except asyncio.CancelledError:
                        raise
                    except Exception as error:
                        failed = self.ledger.append({
                            "event_type": "EXECUTION_FAILED",
                            "task_id": task_id,
                            "file_hash": file_hash,
                            "file_uri": file_uri,
                            "state": "FAILED",
                            "timestamp": time.time(),
                            "meta": {"error": str(error), "route": route},
                        })
                        handle_failure(
                            projection,
                            failed.dict(),
                            self.ledger,
                            self._schedule_requeue_callback,
                        )
                    else:
                        self.ledger.append({
                            "event_type": "RESULT",
                            "task_id": task_id,
                            "file_hash": file_hash,
                            "file_uri": file_uri,
                            "state": "SUCCEEDED",
                            "timestamp": time.time(),
                            "meta": result,
                        })
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("Worker failed while processing queue item")
                finally:
                    self.queue.task_done()
            except asyncio.CancelledError:
                break

    def _schedule_requeue_callback(self, task_id: str, file_uri: str, route: str, file_hash: str, delay: float = 0.0):
        """Recovery engine calls this to schedule a delayed requeue."""
        if self._shutdown:
            return
        if delay <= 0:
            self.enqueue(task_id, file_uri, route, file_hash)
            return
        loop = asyncio.get_event_loop()
        handle = loop.call_later(
            delay, lambda: self.enqueue(task_id, file_uri, route, file_hash)
        )
        self._scheduled_handles.add(handle)

        def _cleanup(h=handle):
            self._scheduled_handles.discard(h)

        loop.call_later(delay + 1.0, _cleanup)

    def enqueue(self, task_id: str, file_uri: str, route: str, file_hash: str):
        if self._shutdown:
            # reject new enqueues during shutdown
            return
        self.queue.put_nowait({"task_id": task_id, "file_uri": file_uri, "route": route, "file_hash": file_hash})

    def qsize(self) -> int:
        return self.queue.qsize()

    # Convenience synchronous wrapper for testing/CLI
    def enqueue_sync(self, task_id: str, file_uri: str, route: str, file_hash: str):
        self.enqueue(task_id, file_uri, route, file_hash)
