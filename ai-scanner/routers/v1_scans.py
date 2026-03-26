"""v1 任务查询路由 (Phase 1.2)。

提供：
- GET /v1/scans/{scan_id}        — 查询任务状态
- GET /v1/scans/{scan_id}/result  — 查询扫描结果
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from models_v1 import (
    EngineResult,
    EngineStatus,
    ErrorDetail,
    ErrorResponse,
    ResultSemantics,
    ScanResult,
    ScanStatus,
    ScanSummary,
    ScanTask,
)

router = APIRouter(prefix="/v1/scans", tags=["v1-scans"])

# 仓储实例由 main.py 启动时注入
_repo = None


def set_repository(repo) -> None:
    """由 main.py 调用，注入仓储实例。"""
    global _repo
    _repo = repo


def _get_repo():
    if _repo is None:
        raise RuntimeError("Repository not initialized")
    return _repo


# ── 终态集合 ──────────────────────────────────────────

_TERMINAL_STATES = {
    ScanStatus.COMPLETED,
    ScanStatus.PARTIAL_SUCCESS,
    ScanStatus.FAILED,
    ScanStatus.CANCELLED,
}


# ── 路由 ──────────────────────────────────────────────


@router.get("/{scan_id}", response_model=ScanTask)
async def get_scan_task(scan_id: str):
    """查询任务状态。"""
    repo = _get_repo()
    task = await repo.get_task(scan_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code="SCAN_NOT_FOUND",
                    message="Scan task not found",
                    scan_id=scan_id,
                )
            ).model_dump(),
        )
    return task


@router.get("/{scan_id}/result", response_model=ScanResult)
async def get_scan_result(scan_id: str):
    """查询扫描结果。仅终态可查。"""
    repo = _get_repo()
    task = await repo.get_task(scan_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code="SCAN_NOT_FOUND",
                    message="Scan task not found",
                    scan_id=scan_id,
                )
            ).model_dump(),
        )

    # 非终态 → 409
    if task.status not in _TERMINAL_STATES:
        raise HTTPException(
            status_code=409,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code="SCAN_NOT_READY",
                    message="Scan is still in progress",
                    scan_id=scan_id,
                )
            ).model_dump(),
        )

    # 查询结果
    result = await repo.get_result(scan_id)
    if result is not None:
        return result

    # 结果缺失处理 — 按任务状态区分
    if task.status in (ScanStatus.FAILED, ScanStatus.CANCELLED):
        # failed/cancelled 无结果是正常场景 → 返回最小 failed ScanResult
        return ScanResult(
            scan_id=scan_id,
            scan_type=task.scan_type,
            status=task.status,
            summary=ScanSummary(
                result_semantics=ResultSemantics.SCAN_FAILED,
                overall_safe=False,
                total_findings=0,
            ),
            findings=[],
            engine_results=[],
            warnings=[task.error] if task.error else [],
        )

    # completed/partial_success 却无结果 → 数据不一致，返回 500
    raise HTTPException(
        status_code=500,
        detail=ErrorResponse(
            error=ErrorDetail(
                code="RESULT_DATA_MISSING",
                message="Task is marked as completed but result data is missing, possible data corruption",
                scan_id=scan_id,
            )
        ).model_dump(),
    )
