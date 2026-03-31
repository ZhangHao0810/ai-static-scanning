"""v1 路由层测试 (Phase 1.2)。"""

from __future__ import annotations

import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import datetime, timezone

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from api_errors import register_exception_handlers
from models_v1 import (
    EngineResult,
    EngineStatus,
    ResultSemantics,
    ScanResult,
    ScanStatus,
    ScanSummary,
    ScanTask,
    ScanType,
    SeverityLevel,
    UnifiedFinding,
)
from repositories.helpers import create_scan_task, start_scan_task, complete_scan_task, fail_scan_task
from repositories.sqlite import SQLiteScanTaskRepository
from routers.v1_scans import router, set_repository

import uuid


# ── Fixtures ──────────────────────────────────────────


@pytest.fixture
def tmp_db(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture
def app_and_repo(tmp_db):
    """创建 FastAPI 测试应用并注入仓储。"""

    async def _setup():
        repo = SQLiteScanTaskRepository(tmp_db)
        await repo.initialize()
        app = FastAPI()
        register_exception_handlers(app)
        set_repository(repo)
        app.include_router(router)
        return app, repo

    app, repo = asyncio.get_event_loop().run_until_complete(_setup())
    yield app, repo
    asyncio.get_event_loop().run_until_complete(repo.close())


def _make_task_model(
    scan_id: str | None = None,
    status: ScanStatus = ScanStatus.QUEUED,
) -> ScanTask:
    """直接构造 ScanTask 模型（绕过 helper，用于模拟异常数据）。"""
    return ScanTask(
        scan_id=scan_id or str(uuid.uuid4()),
        scan_type=ScanType.PROMPT,
        status=status,
        created_at=datetime.now(timezone.utc),
        request_meta={},
    )


def _make_result(scan_id: str, has_findings: bool = True) -> ScanResult:
    findings = []
    if has_findings:
        findings.append(
            UnifiedFinding(
                engine="llm_guard",
                category="injection",
                severity=SeverityLevel.HIGH,
                title="Test",
                description="Test finding",
            )
        )
    engine_results = [
        EngineResult(engine="llm_guard", status=EngineStatus.COMPLETED, duration_ms=50, findings_count=len(findings))
    ]
    summary = ScanSummary.compute(findings, engine_results)
    return ScanResult(
        scan_id=scan_id,
        scan_type=ScanType.PROMPT,
        status=ScanStatus.COMPLETED,
        summary=summary,
        findings=findings,
        engine_results=engine_results,
    )


# ── GET /v1/scans/{scan_id} ──────────────────────────


class TestGetTask:
    @pytest.mark.full_regression
    def test_get_task_success(self, app_and_repo):
        app, repo = app_and_repo

        async def _run():
            task = await create_scan_task(repo, ScanType.PROMPT, {"text": "hello"})
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(f"/v1/scans/{task.scan_id}")
            assert resp.status_code == 200
            data = resp.json()
            assert data["scan_id"] == task.scan_id
            assert data["scan_type"] == "prompt"
            assert data["status"] == "queued"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_task_not_found(self, app_and_repo):
        app, repo = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/v1/scans/nonexistent-id")
            assert resp.status_code == 404
            data = resp.json()
            assert data["error"]["code"] == "SCAN_NOT_FOUND"

        asyncio.get_event_loop().run_until_complete(_run())


# ── GET /v1/scans/{scan_id}/result ────────────────────


class TestGetResult:
    @pytest.mark.full_regression
    def test_get_result_completed(self, app_and_repo):
        app, repo = app_and_repo

        async def _run():
            task = await create_scan_task(repo, ScanType.PROMPT, {})
            await start_scan_task(repo, task.scan_id)
            result = _make_result(task.scan_id)
            await complete_scan_task(repo, task.scan_id, result, ScanStatus.COMPLETED)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(f"/v1/scans/{task.scan_id}/result")
            assert resp.status_code == 200
            data = resp.json()
            assert data["scan_id"] == task.scan_id
            assert data["summary"]["result_semantics"] == "findings_detected"
            assert len(data["findings"]) == 1

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_result_not_ready_running(self, app_and_repo):
        app, repo = app_and_repo

        async def _run():
            task = await create_scan_task(repo, ScanType.PROMPT, {})
            await start_scan_task(repo, task.scan_id)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(f"/v1/scans/{task.scan_id}/result")
            assert resp.status_code == 409
            data = resp.json()
            assert data["error"]["code"] == "SCAN_NOT_READY"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_result_not_ready_queued(self, app_and_repo):
        app, repo = app_and_repo

        async def _run():
            task = await create_scan_task(repo, ScanType.MCP, {"target_mode": "remote"})

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(f"/v1/scans/{task.scan_id}/result")
            assert resp.status_code == 409
            data = resp.json()
            assert data["error"]["code"] == "SCAN_NOT_READY"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_result_failed_no_result(self, app_and_repo):
        """failed 但无结果记录 → 200 + 最小 failed ScanResult。"""
        app, repo = app_and_repo

        async def _run():
            task = await create_scan_task(repo, ScanType.PROMPT, {})
            await start_scan_task(repo, task.scan_id)
            await fail_scan_task(repo, task.scan_id, "Engine crashed")

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(f"/v1/scans/{task.scan_id}/result")
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "failed"
            assert data["summary"]["result_semantics"] == "scan_failed"
            assert data["summary"]["overall_safe"] is False
            assert data["findings"] == []
            assert "Engine crashed" in data["warnings"]

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_result_not_found(self, app_and_repo):
        app, repo = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/v1/scans/nonexistent/result")
            assert resp.status_code == 404
            data = resp.json()
            assert data["error"]["code"] == "SCAN_NOT_FOUND"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_result_completed_but_missing_returns_500(self, app_and_repo):
        """completed 但结果缺失 → 500 RESULT_DATA_MISSING，不伪造 scan_failed。"""
        app, repo = app_and_repo

        async def _run():
            # 手动构造一个 completed 任务但不写结果（模拟数据损坏）
            task = _make_task_model(status=ScanStatus.QUEUED)
            await repo.save_task(task)
            task.status = ScanStatus.RUNNING
            await repo.update_task(task)
            task.status = ScanStatus.COMPLETED
            await repo.update_task(task)
            # 不调用 save_result — 模拟写入失败

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(f"/v1/scans/{task.scan_id}/result")
            assert resp.status_code == 500
            data = resp.json()
            assert data["error"]["code"] == "RESULT_DATA_MISSING"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_result_partial_success_but_missing_returns_500(self, app_and_repo):
        """partial_success 但结果缺失 → 500 RESULT_DATA_MISSING。"""
        app, repo = app_and_repo

        async def _run():
            task = _make_task_model(status=ScanStatus.QUEUED)
            await repo.save_task(task)
            task.status = ScanStatus.RUNNING
            await repo.update_task(task)
            task.status = ScanStatus.PARTIAL_SUCCESS
            await repo.update_task(task)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(f"/v1/scans/{task.scan_id}/result")
            assert resp.status_code == 500
            data = resp.json()
            assert data["error"]["code"] == "RESULT_DATA_MISSING"

        asyncio.get_event_loop().run_until_complete(_run())
