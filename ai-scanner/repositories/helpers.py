"""任务生命周期 helper (Phase 1.2)。

封装 create / start / complete / fail 四个操作，供 1.3+ 扫描路由直接调用。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from models_v1 import ScanResult, ScanStatus, ScanTask, ScanType
from repositories.base import ScanTaskRepository


async def create_scan_task(
    repo: ScanTaskRepository,
    scan_type: ScanType,
    request_meta: dict,
) -> ScanTask:
    """创建任务并持久化，返回 queued 状态的 ScanTask。"""
    task = ScanTask(
        scan_id=str(uuid.uuid4()),
        scan_type=scan_type,
        status=ScanStatus.QUEUED,
        created_at=datetime.now(timezone.utc),
        request_meta=request_meta,
    )
    await repo.save_task(task)
    return task


async def start_scan_task(
    repo: ScanTaskRepository,
    scan_id: str,
) -> None:
    """将任务从 queued 转为 running，设置 started_at。

    职责边界：queued → running 的唯一入口。
    调用时机：1.3+ 扫描路由在实际开始执行引擎前调用。
    守卫：若当前状态非 queued，仓储层 update_task 会抛 ValueError。
    """
    task = await repo.get_task(scan_id)
    if task is None:
        raise ValueError(f"Task {scan_id} not found")
    if task.status != ScanStatus.QUEUED:
        raise ValueError(
            f"Invalid status transition: {task.status.value} -> running "
            f"(start_scan_task requires queued)"
        )
    task.status = ScanStatus.RUNNING
    task.started_at = datetime.now(timezone.utc)
    await repo.update_task(task)


async def complete_scan_task(
    repo: ScanTaskRepository,
    scan_id: str,
    result: ScanResult,
    status: ScanStatus,
) -> None:
    """标记任务完成（completed 或 partial_success），写入结果。"""
    if status not in (ScanStatus.COMPLETED, ScanStatus.PARTIAL_SUCCESS):
        raise ValueError(f"complete_scan_task only accepts completed/partial_success, got {status.value}")

    task = await repo.get_task(scan_id)
    if task is None:
        raise ValueError(f"Task {scan_id} not found")
    # 先写结果，再更新状态 — 避免"状态已完成但结果缺失"的不一致窗口
    await repo.save_result(scan_id, result)
    task.status = status
    task.finished_at = datetime.now(timezone.utc)
    await repo.update_task(task)


async def fail_scan_task(
    repo: ScanTaskRepository,
    scan_id: str,
    error: str,
    result: ScanResult | None = None,
) -> None:
    """标记任务失败，可选写入部分结果。"""
    task = await repo.get_task(scan_id)
    if task is None:
        raise ValueError(f"Task {scan_id} not found")
    task.status = ScanStatus.FAILED
    task.error = error
    task.finished_at = datetime.now(timezone.utc)
    await repo.update_task(task)
    if result is not None:
        await repo.save_result(scan_id, result)
