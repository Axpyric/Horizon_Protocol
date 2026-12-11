from typing import Any, Dict, List


def decide_next_action(projection: Dict[str, Any], events: List[Dict[str, Any]]) -> Dict[str, str]:
    latest = events[-1] if events else projection
    if not latest:
        return {"action": "execute"}
    if latest.get("event_type") in {"RESULT", "DEAD_LETTER"}:
        return {"action": "noop" if latest["event_type"] == "RESULT" else "drop"}
    return {"action": "execute"}


def short_history(events: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, Any]]:
    return events[-limit:]
