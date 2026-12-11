import time
from typing import Any, Callable, Dict


MAX_RETRIES = 3
BASE_DELAY_SECONDS = 1.0
MAX_DELAY_SECONDS = 30.0


def handle_failure(
    projection: Dict[str, Any],
    last_event: Dict[str, Any],
    ledger,
    schedule_requeue: Callable[[str, str, str, str, float], None],
) -> None:
    task_id = last_event["task_id"]
    failure_count = 0
    for event in reversed(ledger.read_all_raw()):
        if event.get("task_id") != task_id:
            continue
        if event.get("event_type") in {"RESULT", "DEAD_LETTER"}:
            break
        if event.get("event_type") == "EXECUTION_FAILED":
            failure_count += 1
    file_uri = last_event.get("file_uri", "")
    route = last_event.get("meta", {}).get("route", "payout")
    file_hash = last_event.get("file_hash", "")

    if failure_count > MAX_RETRIES:
        ledger.append({
            "event_type": "DEAD_LETTER",
            "task_id": task_id,
            "file_uri": file_uri,
            "file_hash": file_hash,
            "state": "FAILED",
            "timestamp": time.time(),
            "meta": {"failure_count": failure_count},
        })
        return

    delay = min(BASE_DELAY_SECONDS * (2 ** (failure_count - 1)), MAX_DELAY_SECONDS)
    ledger.append({
        "event_type": "RETRY",
        "task_id": task_id,
        "file_uri": file_uri,
        "file_hash": file_hash,
        "state": "RETRYING",
        "timestamp": time.time(),
        "meta": {"failure_count": failure_count, "route": route},
    })
    schedule_requeue(task_id, file_uri, route, file_hash, delay)
