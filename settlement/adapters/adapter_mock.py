import json
import os
import time
import hashlib
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict


def execute_payout(proposal: Dict[str, Any]) -> Dict[str, Any]:
    """Write a local mock receipt; this adapter never transfers funds."""
    proposal_id = proposal.get("proposal_id")
    allocations = proposal.get("currency_allocations")
    if not isinstance(proposal_id, str) or not proposal_id:
        raise ValueError("Payout proposal has no proposal_id")
    if not isinstance(allocations, dict) or not allocations:
        raise ValueError("Payout proposal has no currency_allocations")

    has_positive_allocation = False
    for recipient, currencies in allocations.items():
        if not isinstance(recipient, str) or not recipient:
            raise ValueError("Payout recipient must be a non-empty string")
        if not isinstance(currencies, dict) or not currencies:
            raise ValueError(f"Payout recipient {recipient!r} has no currency allocations")
        for currency, raw_amount in currencies.items():
            if not isinstance(currency, str) or not currency:
                raise ValueError("Currency code must be a non-empty string")
            try:
                amount = Decimal(str(raw_amount))
            except (InvalidOperation, ValueError) as error:
                raise ValueError(f"Allocation for {currency} must be a decimal amount") from error
            if not amount.is_finite() or amount < 0:
                raise ValueError(f"Allocation for {currency} must be finite and non-negative")
            has_positive_allocation = has_positive_allocation or amount > 0
    if not has_positive_allocation:
        raise ValueError("Payout proposal has no positive allocations")

    receipt = {
        "receipt_id": f"mock-{proposal_id}",
        "proposal_id": proposal_id,
        "status": "MOCK_EXECUTED",
        "executed_at": time.time(),
        "allocations": allocations,
    }
    out_dir = Path(os.environ.get("SETTLEMENT_OUTPUT_DIR", "settlement/out"))
    out_dir.mkdir(parents=True, exist_ok=True)
    output_id = hashlib.sha256(proposal_id.encode("utf-8")).hexdigest()
    output = out_dir / f"execution-{output_id}.json"
    output.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return receipt
