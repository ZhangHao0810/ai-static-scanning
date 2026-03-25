"""异步任务管理器（内存存储）。"""
import uuid
from datetime import datetime, timezone

from models import ScanCategory, ScanResult, ScanTask, TaskStatus


class TaskStore:
    def __init__(self):
        self._tasks: dict[str, ScanTask] = {}

    def create(self, category: ScanCategory, target: str) -> ScanTask:
        task = ScanTask(
            task_id=str(uuid.uuid4()),
            scan_category=category,
            status=TaskStatus.PENDING,
            target=target,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        self._tasks[task.task_id] = task
        return task

    def get(self, task_id: str) -> ScanTask | None:
        return self._tasks.get(task_id)

    def list_recent(self, limit: int = 50) -> list[ScanTask]:
        return sorted(
            self._tasks.values(),
            key=lambda t: t.created_at,
            reverse=True,
        )[:limit]

    def mark_running(self, task_id: str):
        task = self._tasks.get(task_id)
        if task:
            task.status = TaskStatus.RUNNING

    def mark_completed(self, task_id: str, result: ScanResult):
        task = self._tasks.get(task_id)
        if task:
            task.status = TaskStatus.COMPLETED
            task.result = result
            task.finished_at = datetime.now(timezone.utc).isoformat()

    def mark_failed(self, task_id: str, error: str):
        task = self._tasks.get(task_id)
        if task:
            task.status = TaskStatus.FAILED
            task.error = error
            task.finished_at = datetime.now(timezone.utc).isoformat()


# 全局单例
store = TaskStore()
