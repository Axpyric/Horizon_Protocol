import asyncio

import pytest

from app.ledger import Ledger
from app.execution.payout_executor import PayoutExecutor
from app.worker.manager import WorkerManager
from settlement.adapters.adapter_mock import execute_payout
from settlement.core import compute_settlement_proposal
from settlement.ledger import init_db, append_transaction, load_transaction


def test_payout_executor_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("SETTLEMENT_DB_PATH", str(tmp_path / "settlement.sqlite3"))
    out_dir = tmp_path / "out"
    monkeypatch.setenv("SETTLEMENT_OUTPUT_DIR", str(out_dir))

    # create deterministic proposal
    attr = {"attribution_id": "attr-x", "payout_map": {"alice": "1.0"}, "result_node_id": "node-x"}
    trust = {"score_id": "s-x", "interpretation": "TRUSTED"}
    ruleset = {"version": "1.0.0", "eligibility": {"allowed_interpretations": ["TRUSTED", "CANONICAL", "STABLE"]}}
    proposal, _ = compute_settlement_proposal(
        attr, trust, ruleset, {"USD": "10.00"}, "period-test"
    )
    # persist into settlement ledger DB
    init_db()
    append_transaction(proposal, status="PROPOSED")
    pid = proposal["proposal_id"]

    # prepare orchestrator ledger and manager
    ledger_path = tmp_path / "ledger.jsonl"
    ledger = Ledger(ledger_path)
    manager = WorkerManager(ledger=ledger)

    async def _run():
        await manager.start()
        # enqueue payout: task_id == proposal_id; route 'payout' selects PayoutExecutor
        manager.enqueue(pid, "", "payout", pid)
        manager.enqueue(pid, "", "payout", pid)
        await asyncio.wait_for(manager.queue.join(), timeout=2.0)
        await manager.stop(drain_timeout=2.0)

    asyncio.run(_run())
    # verify settlement DB updated to EXECUTED
    tx = load_transaction(pid)
    assert tx is not None
    assert tx["status"] == "EXECUTED"
    assert tx["receipt"]["status"] == "MOCK_EXECUTED"

    # ensure the mock receipt and worker completion event were persisted
    found = list(out_dir.glob("execution-*.json"))
    assert len(found) == 1
    result = ledger.last_event_for(pid)
    assert result is not None
    assert result.event_type == "RESULT"
    assert result.meta["receipt"]["status"] == "MOCK_EXECUTED"
    events = [event for event in ledger.read_all_raw() if event["event_type"] == "RESULT"]
    assert len(events) == 1


def test_missing_proposal_does_not_create_success(tmp_path, monkeypatch):
    monkeypatch.setenv("SETTLEMENT_DB_PATH", str(tmp_path / "settlement.sqlite3"))
    monkeypatch.setenv("SETTLEMENT_OUTPUT_DIR", str(tmp_path / "out"))
    init_db()

    async def _run():
        return await PayoutExecutor().run(
            "missing-proposal",
            "",
            "payout",
            Ledger(tmp_path / "ledger.jsonl"),
        )

    with pytest.raises(FileNotFoundError, match="No stored proposal"):
        asyncio.run(_run())
    assert load_transaction("missing-proposal") is None


def test_worker_finishes_failed_item_without_marking_success(tmp_path, monkeypatch):
    monkeypatch.setenv("SETTLEMENT_DB_PATH", str(tmp_path / "settlement.sqlite3"))
    monkeypatch.setenv("SETTLEMENT_OUTPUT_DIR", str(tmp_path / "out"))
    init_db()
    ledger = Ledger(tmp_path / "worker.jsonl")
    manager = WorkerManager(ledger)

    async def _run():
        await manager.start()
        manager.enqueue("missing-proposal", "", "payout", "missing-proposal")
        await asyncio.wait_for(manager.queue.join(), timeout=2.0)
        await manager.stop(drain_timeout=2.0)

    asyncio.run(_run())
    event = ledger.last_event_for("missing-proposal")
    assert event is not None
    assert event.event_type == "RETRY"
    assert event.state == "RETRYING"


def test_executed_transaction_cannot_be_downgraded(tmp_path, monkeypatch):
    monkeypatch.setenv("SETTLEMENT_DB_PATH", str(tmp_path / "settlement.sqlite3"))
    proposal = {
        "proposal_id": "proposal-1",
        "currency_allocations": {"alice": {"USD": "1.00"}},
    }
    receipt = {
        "proposal_id": "proposal-1",
        "receipt_id": "mock-proposal-1",
        "status": "MOCK_EXECUTED",
    }
    append_transaction(proposal, status="PROPOSED")
    append_transaction(proposal, status="EXECUTED", receipt=receipt)

    with pytest.raises(ValueError, match="cannot be downgraded"):
        append_transaction(proposal, status="PROPOSED")

    transaction = load_transaction("proposal-1")
    assert transaction is not None
    assert transaction["status"] == "EXECUTED"
    assert transaction["receipt"] == receipt


def test_mock_adapter_rejects_zero_allocations_and_sanitizes_output_path(
    tmp_path, monkeypatch
):
    out_dir = tmp_path / "out"
    monkeypatch.setenv("SETTLEMENT_OUTPUT_DIR", str(out_dir))

    with pytest.raises(ValueError, match="positive allocations"):
        execute_payout({
            "proposal_id": "empty",
            "currency_allocations": {"alice": {"USD": "0.00"}},
        })

    receipt = execute_payout({
        "proposal_id": "../../outside",
        "currency_allocations": {"alice": {"USD": "1.00"}},
    })
    outputs = list(out_dir.glob("execution-*.json"))
    assert len(outputs) == 1
    assert outputs[0].parent == out_dir
    assert receipt["proposal_id"] == "../../outside"
