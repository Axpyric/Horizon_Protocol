#!/usr/bin/env python3
"""
scripts/execute_internal_payout.py

Small CLI helper to enqueue an internal payout execution via the in-process WorkerManager.
This is for local testing/demo only (no HTTP exposure and no real payments).

Usage:
  python -m scripts.execute_internal_payout --demo
  python -m scripts.execute_internal_payout <proposal_id> [--file <proposal_json_path>]

The command starts its own in-process worker and writes a mock execution receipt.
"""
import asyncio
import argparse
import json
from pathlib import Path

from app.ledger import Ledger
from app.worker.manager import WorkerManager


async def execute(proposal_id: str, file_uri: str, ledger_path: Path, timeout: float) -> dict:
    manager = WorkerManager(Ledger(ledger_path))
    await manager.start()
    try:
        manager.enqueue(proposal_id, file_uri, "payout", file_hash=proposal_id)
        await asyncio.wait_for(manager.queue.join(), timeout=timeout)
        event = manager.ledger.last_event_for(proposal_id)
        if event is None or event.event_type != "RESULT":
            detail = event.dict() if event is not None else "no ledger event"
            raise RuntimeError(f"Payout simulation did not succeed: {detail}")
        return event.meta or {}
    finally:
        await manager.stop(drain_timeout=timeout)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run a local mock payout simulation; no real funds are transferred."
    )
    parser.add_argument(
        "proposal_id", nargs="?", help="Proposal ID stored in the settlement ledger"
    )
    parser.add_argument("--demo", action="store_true", help="Create and execute a sample proposal")
    parser.add_argument("--file", dest="file_uri", default="", help="Proposal JSON file fallback")
    parser.add_argument("--ledger", type=Path, default=Path("worker-ledger.jsonl"))
    parser.add_argument("--timeout", type=float, default=10.0)
    arguments = parser.parse_args(argv)
    if arguments.timeout <= 0:
        parser.error("--timeout must be positive")
    if arguments.demo and arguments.proposal_id:
        parser.error("do not provide proposal_id together with --demo")
    if not arguments.demo and not arguments.proposal_id:
        parser.error("provide proposal_id or use --demo")

    proposal_id = arguments.proposal_id
    if arguments.demo:
        from settlement.core import compute_settlement_proposal
        from settlement.ledger import append_transaction

        proposal, _ = compute_settlement_proposal(
            {
                "attribution_id": "demo",
                "payout_map": {"alice": "1"},
                "result_node_id": "demo-asset",
            },
            {"score_id": "demo", "interpretation": "TRUSTED"},
            {"version": "1.0.0", "eligibility": {"allowed_interpretations": ["TRUSTED"]}},
            {"USD": "10.00"},
            "local-demo",
        )
        append_transaction(proposal, status="PROPOSED")
        proposal_id = proposal["proposal_id"]

    result = asyncio.run(
        execute(proposal_id, arguments.file_uri, arguments.ledger, arguments.timeout)
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
