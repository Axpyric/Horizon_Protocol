#!/usr/bin/env python3
"""
app/execution/payout_executor.py

Internal-only payout executor that wraps settlement.adapters.adapter_mock.
This executor is intentionally NOT exposed over HTTP; it is invoked by the
WorkerManager in-process. It writes an execution receipt and records status
via settlement.ledger.append_transaction() for persistence.
"""
from pathlib import Path
from typing import Any, Dict
import time
import json
import asyncio
from ..ledger import Ledger
from settlement.adapters.adapter_mock import execute_payout
from settlement.ledger import append_transaction, load_transaction


class PayoutExecutor:
    """
    Executor interface compatible with execution_router.ExecutorBase / SimpleExecutor style.
    run(task_id, file_uri, route, ledger) -> returns result dict
    """

    async def run(self, task_id: str, file_uri: str, route: str, ledger: Ledger) -> Dict[str, Any]:
        transaction = await asyncio.to_thread(load_transaction, task_id)
        if transaction and transaction.get("status") == "EXECUTED":
            receipt = transaction.get("receipt")
            if not isinstance(receipt, dict):
                raise RuntimeError(f"Executed proposal {task_id} has no receipt")
            return {"receipt": receipt, "already_executed": True}

        if transaction and transaction.get("proposal"):
            proposal = transaction["proposal"]
        elif file_uri:
            with Path(file_uri).open("r", encoding="utf-8") as stream:
                proposal = json.load(stream)
        else:
            raise FileNotFoundError(f"No stored proposal or file path for {task_id}")

        if not isinstance(proposal, dict):
            raise ValueError("Payout proposal must be a JSON object")
        if proposal.get("proposal_id") != task_id:
            raise ValueError("Proposal ID does not match the requested task ID")

        receipt = await asyncio.to_thread(execute_payout, proposal)
        await asyncio.to_thread(
            append_transaction,
            proposal,
            status="EXECUTED",
            receipt=receipt,
        )
        return {
            "receipt": receipt,
            "executed_at": receipt.get("executed_at", time.time()),
            "status": "EXECUTED",
        }
