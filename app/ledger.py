import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class LedgerEvent:
    event_type: str
    task_id: str
    file_hash: str = ""
    file_uri: str = ""
    state: str = ""
    timestamp: float = 0.0
    meta: Optional[Dict[str, Any]] = None

    def dict(self) -> Dict[str, Any]:
        return {
            "event_type": self.event_type,
            "task_id": self.task_id,
            "file_hash": self.file_hash,
            "file_uri": self.file_uri,
            "state": self.state,
            "timestamp": self.timestamp,
            "meta": self.meta or {},
        }


class Ledger:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._projection = None

    def append(self, event: Dict[str, Any]) -> LedgerEvent:
        normalized = LedgerEvent(
            event_type=event["event_type"],
            task_id=event["task_id"],
            file_hash=event.get("file_hash", ""),
            file_uri=event.get("file_uri", ""),
            state=event.get("state", ""),
            timestamp=float(event.get("timestamp", 0.0)),
            meta=event.get("meta") or {},
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(normalized.dict(), sort_keys=True) + "\n")
        if self._projection is not None:
            self._projection.apply(normalized.dict())
        return normalized

    def read_all_raw(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        events = []
        with self.path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError as error:
                    raise ValueError(f"Invalid ledger JSON on line {line_number}") from error
        return events

    def last_event_for(self, task_id: str) -> Optional[LedgerEvent]:
        for event in reversed(self.read_all_raw()):
            if event.get("task_id") == task_id:
                return LedgerEvent(
                    event_type=event["event_type"],
                    task_id=event["task_id"],
                    file_hash=event.get("file_hash", ""),
                    file_uri=event.get("file_uri", ""),
                    state=event.get("state", ""),
                    timestamp=float(event.get("timestamp", 0.0)),
                    meta=event.get("meta") or {},
                )
        return None

    def set_projection(self, projection) -> None:
        self._projection = projection
