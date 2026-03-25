"""任务查询路由。"""
from fastapi import APIRouter, HTTPException

from models import ScanTask
from task_store import store

router = APIRouter(prefix="/api", tags=["tasks"])


@router.get("/task/{task_id}", summary="查询扫描任务状态与结果")
async def get_task(task_id: str) -> ScanTask:
    task = store.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task


@router.get("/tasks", summary="列出最近的扫描任务")
async def list_tasks(limit: int = 50) -> list[ScanTask]:
    return store.list_recent(limit)
