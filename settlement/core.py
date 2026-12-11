import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any, Dict, Tuple


CENT = Decimal("0.01")


def _decimal(value: Any, label: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{label} must be a decimal amount") from error
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{label} must be a finite non-negative amount")
    return amount


def compute_settlement_proposal(
    attribution: Dict[str, Any],
    trust: Dict[str, Any],
    ruleset: Dict[str, Any],
    funds: Dict[str, Any],
    period_id: str,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    allowed = ruleset.get("eligibility", {}).get("allowed_interpretations", [])
    interpretation = trust.get("interpretation")
    if interpretation not in allowed:
        raise ValueError(f"Trust interpretation {interpretation!r} is not eligible")

    payout_map = attribution.get("payout_map")
    if not isinstance(payout_map, dict) or not payout_map:
        raise ValueError("Attribution must include a non-empty payout_map")
    recipients = sorted(payout_map)
    weights = {recipient: _decimal(payout_map[recipient], "Payout weight") for recipient in recipients}
    total_weight = sum(weights.values(), Decimal("0"))
    if total_weight <= 0:
        raise ValueError("Payout weights must sum to a positive amount")

    allocations: Dict[str, Dict[str, str]] = {recipient: {} for recipient in recipients}
    for currency, raw_amount in sorted(funds.items()):
        amount = _decimal(raw_amount, f"Funds for {currency}")
        remaining = amount.quantize(CENT, rounding=ROUND_DOWN)
        for recipient in recipients[:-1]:
            share = (amount * weights[recipient] / total_weight).quantize(CENT, rounding=ROUND_DOWN)
            allocations[recipient][currency] = f"{share:.2f}"
            remaining -= share
        allocations[recipients[-1]][currency] = f"{remaining:.2f}"

    identity = {
        "attribution": attribution,
        "trust": trust,
        "ruleset": ruleset,
        "funds": funds,
        "period_id": period_id,
    }
    proposal_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()
    proposal = {
        "proposal_id": proposal_id,
        "asset_id": attribution.get("result_node_id"),
        "period_id": period_id,
        "currency_allocations": allocations,
        "status": "PROPOSED",
    }
    return proposal, {"total_weight": str(total_weight), "recipient_count": len(recipients)}
