"""仓储协议定义 — 任务持久化的抽象层。"""

from __future__ import annotations

from typing import Protocol

from models_v1 import ScanResult, ScanTask


class ScanTaskRepository(Protocol):
    """任务仓储协议。

    所有实现必须满足：
    - save_task / update_task 持久化任务元数据
    - save_result / get_result 持久化扫描结果（与任务分离存储）
    - update_task 内置状态流转守卫，非法转换抛 ValueError
    - recover_interrupted 在启动时处理 running/queued 僵尸任务
    """

    async def save_task(self, task: ScanTask) -> None:
        """持久化一个新任务。"""
        ...

    async def get_task(self, scan_id: str) -> ScanTask | None:
        """按 scan_id 查询任务，不存在返回 None。"""
        ...

    async def update_task(self, task: ScanTask) -> None:
        """更新任务状态。非法状态流转抛 ValueError。"""
        ...

    async def list_tasks(self, limit: int = 50, offset: int = 0) -> list[ScanTask]:
        """按创建时间倒序列出任务（内部使用，本次不暴露路由）。"""
        ...

    async def save_result(self, scan_id: str, result: ScanResult) -> None:
        """写入扫描结果。"""
        ...

    async def get_result(self, scan_id: str) -> ScanResult | None:
        """按 scan_id 查询扫描结果，不存在返回 None。"""
        ...

    async def recover_interrupted(self) -> int:
        """将所有 running/queued 任务标记为 failed，返回受影响行数。"""
        ...
