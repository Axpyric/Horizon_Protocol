import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Optional


def _db_path() -> Path:
    return Path(os.environ.get("SETTLEMENT_DB_PATH", "settlement/settlement.sqlite3"))


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    return connection


@contextmanager
def _connection():
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db() -> None:
    with _connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                proposal_id TEXT PRIMARY KEY,
                proposal_json TEXT NOT NULL,
                status TEXT NOT NULL,
                receipt_json TEXT
            )
            """
        )


def append_transaction(
    proposal: Dict[str, Any],
    status: str,
    receipt: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    proposal_id = proposal.get("proposal_id")
    if not isinstance(proposal_id, str) or not proposal_id:
        raise ValueError("Proposal must have a non-empty proposal_id")
    if status not in {"PROPOSED", "EXECUTED"}:
        raise ValueError(f"Unsupported settlement status: {status}")
    if status == "EXECUTED" and receipt is None:
        raise ValueError("Executed transactions must include a receipt")
    init_db()
    proposal_json = json.dumps(proposal, sort_keys=True)
    receipt_json = json.dumps(receipt, sort_keys=True) if receipt is not None else None
    with _connection() as connection:
        existing = connection.execute(
            "SELECT proposal_json, status, receipt_json FROM transactions WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()
        if existing and existing["status"] == "EXECUTED":
            if status != "EXECUTED":
                raise ValueError(f"Executed proposal {proposal_id} cannot be downgraded")
            if existing["proposal_json"] != proposal_json:
                raise ValueError(f"Executed proposal {proposal_id} cannot be changed")
            if existing["receipt_json"] != receipt_json:
                raise ValueError(f"Execution receipt for {proposal_id} cannot be replaced")
        connection.execute(
            """
            INSERT INTO transactions (proposal_id, proposal_json, status, receipt_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(proposal_id) DO UPDATE SET
                proposal_json = excluded.proposal_json,
                status = excluded.status,
                receipt_json = COALESCE(excluded.receipt_json, transactions.receipt_json)
            """,
            (proposal_id, proposal_json, status, receipt_json),
        )
    return load_transaction(proposal_id) or {}


def load_transaction(proposal_id: str) -> Optional[Dict[str, Any]]:
    if not _db_path().exists():
        return None
    with _connection() as connection:
        row = connection.execute(
            "SELECT proposal_json, status, receipt_json FROM transactions WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "proposal": json.loads(row["proposal_json"]),
        "status": row["status"],
        "receipt": json.loads(row["receipt_json"]) if row["receipt_json"] else None,
    }


def record_execution_receipt(
    proposal_id: str, receipt: Dict[str, Any]
) -> Dict[str, Any]:
    transaction = load_transaction(proposal_id)
    if transaction is None:
        raise LookupError(f"No settlement proposal found for {proposal_id}")
    if transaction["status"] != "EXECUTED":
        raise ValueError(f"Proposal {proposal_id} is not marked EXECUTED")
    if receipt.get("proposal_id") != proposal_id:
        raise ValueError("Receipt proposal_id does not match the settlement proposal")
    return append_transaction(
        transaction["proposal"],
        status="EXECUTED",
        receipt=receipt,
    )
