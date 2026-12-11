from typing import Any, Dict, Iterable


class Projection:
    def __init__(self, ledger):
        self.ledger = ledger
        self._tasks: Dict[str, Dict[str, Any]] = {}

    def rebuild(self, events: Iterable[Dict[str, Any]]) -> None:
        self._tasks.clear()
        for event in events:
            self.apply(event)

    def apply(self, event: Dict[str, Any]) -> None:
        task_id = event.get("task_id")
        if task_id:
            self._tasks[task_id] = dict(event)

    def get(self, task_id: str):
        return self._tasks.get(task_id)
