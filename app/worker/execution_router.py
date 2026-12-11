from abc import ABC, abstractmethod
from typing import Any, Dict


class ExecutorBase(ABC):
    @abstractmethod
    async def run(self, task_id: str, file_uri: str, route: str, ledger) -> Dict[str, Any]:
        raise NotImplementedError


class SimpleExecutor(ExecutorBase):
    async def run(self, task_id: str, file_uri: str, route: str, ledger) -> Dict[str, Any]:
        return {"task_id": task_id, "route": route, "file_uri": file_uri}
