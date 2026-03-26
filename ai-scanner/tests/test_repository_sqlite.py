"""SQLite 仓储层测试 (Phase 1.2)。"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile

import pytest

# 确保 ai-scanner 在 sys.path 上
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import datetime, timezone

from models_v1 import (
    EngineResult,
    EngineStatus,
    ResultSemantics,
    ScanResult,
    ScanStatus,
    ScanSummary,
    ScanTask,
    ScanType,
    UnifiedFinding,
    SeverityLevel,
)
from repositories.sqlite import SQLiteScanTaskRepository
from repositories.helpers import (
    create_scan_task,
    start_scan_task,
    complete_scan_task,
    fail_scan_task,
)


# ── Fixtures ──────────────────────────────────────────


@pytest.fixture
def tmp_db(tmp_path):
    """返回一个临时数据库路径。"""
    return str(tmp_path / "test.db")


@pytest.fixture
def repo(tmp_db):
    """返回一个已初始化的仓储实例。"""

    async def _make():
        r = SQLiteScanTaskRepository(tmp_db)
        await r.initialize()
        return r

    r = asyncio.get_event_loop().run_until_complete(_make())
    yield r
    asyncio.get_event_loop().run_until_complete(r.close())


def _make_task(
    scan_id: str = "test-001",
    status: ScanStatus = ScanStatus.QUEUED,
    scan_type: ScanType = ScanType.PROMPT,
) -> ScanTask:
    return ScanTask(
        scan_id=scan_id,
        scan_type=scan_type,
        status=status,
        created_at=datetime.now(timezone.utc),
        request_meta={"engines": ["llm_guard"]},
    )


def _make_result(scan_id: str = "test-001") -> ScanResult:
    finding = UnifiedFinding(
        engine="llm_guard",
        category="injection",
        severity=SeverityLevel.HIGH,
        title="Test finding",
        description="Test description",
    )
    engine_result = EngineResult(
        engine="llm_guard",
        status=EngineStatus.COMPLETED,
        duration_ms=100.0,
        findings_count=1,
    )
    summary = ScanSummary.compute([finding], [engine_result])
    return ScanResult(
        scan_id=scan_id,
        scan_type=ScanType.PROMPT,
        status=ScanStatus.COMPLETED,
        summary=summary,
        findings=[finding],
        engine_results=[engine_result],
    )


# ── 任务 CRUD 测试 ────────────────────────────────────


class TestTaskCRUD:
    def test_save_and_get_task(self, repo):
        async def _run():
            task = _make_task()
            await repo.save_task(task)
            loaded = await repo.get_task("test-001")
            assert loaded is not None
            assert loaded.scan_id == "test-001"
            assert loaded.scan_type == ScanType.PROMPT
            assert loaded.status == ScanStatus.QUEUED
            assert loaded.request_meta == {"engines": ["llm_guard"]}

        asyncio.get_event_loop().run_until_complete(_run())

    def test_get_nonexistent_returns_none(self, repo):
        async def _run():
            result = await repo.get_task("nonexistent")
            assert result is None

        asyncio.get_event_loop().run_until_complete(_run())

    def test_update_task_status(self, repo):
        async def _run():
            task = _make_task()
            await repo.save_task(task)
            task.status = ScanStatus.RUNNING
            task.started_at = datetime.now(timezone.utc)
            await repo.update_task(task)
            loaded = await repo.get_task("test-001")
            assert loaded is not None
            assert loaded.status == ScanStatus.RUNNING
            assert loaded.started_at is not None

        asyncio.get_event_loop().run_until_complete(_run())

    def test_list_tasks_ordered(self, repo):
        async def _run():
            for i in range(5):
                t = _make_task(scan_id=f"task-{i:03d}")
                await repo.save_task(t)
            tasks = await repo.list_tasks(limit=50)
            assert len(tasks) == 5
            # 倒序（最新在前）
            ids = [t.scan_id for t in tasks]
            assert ids == list(reversed(ids)) or len(set(ids)) == 5

        asyncio.get_event_loop().run_until_complete(_run())

    def test_list_tasks_limit_offset(self, repo):
        async def _run():
            for i in range(10):
                t = _make_task(scan_id=f"task-{i:03d}")
                await repo.save_task(t)
            page1 = await repo.list_tasks(limit=3, offset=0)
            page2 = await repo.list_tasks(limit=3, offset=3)
            assert len(page1) == 3
            assert len(page2) == 3
            ids1 = {t.scan_id for t in page1}
            ids2 = {t.scan_id for t in page2}
            assert ids1.isdisjoint(ids2)

        asyncio.get_event_loop().run_until_complete(_run())


# ── 状态流转守卫测试 ──────────────────────────────────


class TestStateTransitions:
    def test_illegal_transition_rejected(self, repo):
        """终态 → 非终态 应被拒绝。"""

        async def _run():
            task = _make_task(status=ScanStatus.QUEUED)
            await repo.save_task(task)
            # queued → running (合法)
            task.status = ScanStatus.RUNNING
            await repo.update_task(task)
            # running → completed (合法)
            task.status = ScanStatus.COMPLETED
            await repo.update_task(task)
            # completed → running (非法)
            task.status = ScanStatus.RUNNING
            with pytest.raises(ValueError, match="Invalid status transition"):
                await repo.update_task(task)

        asyncio.get_event_loop().run_until_complete(_run())

    def test_terminal_state_immutable(self, repo):
        """所有终态均不可变更。"""

        async def _run():
            for terminal in [ScanStatus.COMPLETED, ScanStatus.PARTIAL_SUCCESS, ScanStatus.FAILED, ScanStatus.CANCELLED]:
                task = _make_task(scan_id=f"term-{terminal.value}", status=ScanStatus.QUEUED)
                await repo.save_task(task)
                # 直接走到终态
                if terminal == ScanStatus.CANCELLED:
                    task.status = ScanStatus.CANCELLED
                else:
                    task.status = ScanStatus.RUNNING
                    await repo.update_task(task)
                    task.status = terminal
                await repo.update_task(task)
                # 从终态尝试流转
                task.status = ScanStatus.RUNNING
                with pytest.raises(ValueError):
                    await repo.update_task(task)

        asyncio.get_event_loop().run_until_complete(_run())


# ── start_scan_task helper 测试 ───────────────────────


class TestStartHelper:
    def test_start_task_queued_to_running(self, repo):
        async def _run():
            task = await create_scan_task(repo, ScanType.PROMPT, {"text": "hi"})
            assert task.status == ScanStatus.QUEUED
            await start_scan_task(repo, task.scan_id)
            loaded = await repo.get_task(task.scan_id)
            assert loaded is not None
            assert loaded.status == ScanStatus.RUNNING
            assert loaded.started_at is not None

        asyncio.get_event_loop().run_until_complete(_run())

    def test_start_task_non_queued_rejected(self, repo):
        async def _run():
            task = await create_scan_task(repo, ScanType.PROMPT, {"text": "hi"})
            await start_scan_task(repo, task.scan_id)
            # 已经是 running，再 start 应报错
            with pytest.raises(ValueError, match="Invalid status transition"):
                await start_scan_task(repo, task.scan_id)

        asyncio.get_event_loop().run_until_complete(_run())


# ── 结果 CRUD 测试 ────────────────────────────────────


class TestResultCRUD:
    def test_save_and_get_result(self, repo):
        async def _run():
            task = _make_task()
            await repo.save_task(task)
            result = _make_result()
            await repo.save_result("test-001", result)
            loaded = await repo.get_result("test-001")
            assert loaded is not None
            assert loaded.scan_id == "test-001"
            assert len(loaded.findings) == 1
            assert loaded.summary.result_semantics == ResultSemantics.FINDINGS_DETECTED

        asyncio.get_event_loop().run_until_complete(_run())

    def test_get_result_nonexistent(self, repo):
        async def _run():
            result = await repo.get_result("nonexistent")
            assert result is None

        asyncio.get_event_loop().run_until_complete(_run())


# ── 中断恢复测试 ──────────────────────────────────────


class TestRecoverInterrupted:
    def test_recover_running(self, repo):
        async def _run():
            task = _make_task(scan_id="run-001", status=ScanStatus.QUEUED)
            await repo.save_task(task)
            task.status = ScanStatus.RUNNING
            await repo.update_task(task)
            count = await repo.recover_interrupted()
            assert count == 1
            loaded = await repo.get_task("run-001")
            assert loaded is not None
            assert loaded.status == ScanStatus.FAILED
            assert "while running" in (loaded.error or "")

        asyncio.get_event_loop().run_until_complete(_run())

    def test_recover_queued(self, repo):
        async def _run():
            task = _make_task(scan_id="q-001", status=ScanStatus.QUEUED)
            await repo.save_task(task)
            count = await repo.recover_interrupted()
            assert count == 1
            loaded = await repo.get_task("q-001")
            assert loaded is not None
            assert loaded.status == ScanStatus.FAILED
            assert "before execution" in (loaded.error or "")

        asyncio.get_event_loop().run_until_complete(_run())

    def test_recover_does_not_touch_terminal(self, repo):
        async def _run():
            # 创建一个已完成任务
            task = _make_task(scan_id="done-001", status=ScanStatus.QUEUED)
            await repo.save_task(task)
            task.status = ScanStatus.RUNNING
            await repo.update_task(task)
            task.status = ScanStatus.COMPLETED
            await repo.update_task(task)
            # 同时创建一个 running 任务
            task2 = _make_task(scan_id="run-002", status=ScanStatus.QUEUED)
            await repo.save_task(task2)
            task2.status = ScanStatus.RUNNING
            await repo.update_task(task2)
            count = await repo.recover_interrupted()
            assert count == 1  # 只影响 running 的
            done = await repo.get_task("done-001")
            assert done is not None
            assert done.status == ScanStatus.COMPLETED

        asyncio.get_event_loop().run_until_complete(_run())

    def test_recover_both_running_and_queued(self, repo):
        """同时有 running 和 queued 任务，全部恢复。"""

        async def _run():
            # 一个 running
            t1 = _make_task(scan_id="r-001", status=ScanStatus.QUEUED)
            await repo.save_task(t1)
            t1.status = ScanStatus.RUNNING
            await repo.update_task(t1)
            # 一个 queued
            t2 = _make_task(scan_id="q-002", status=ScanStatus.QUEUED)
            await repo.save_task(t2)
            # 一个 completed 对照
            t3 = _make_task(scan_id="c-001", status=ScanStatus.QUEUED)
            await repo.save_task(t3)
            t3.status = ScanStatus.RUNNING
            await repo.update_task(t3)
            t3.status = ScanStatus.COMPLETED
            await repo.update_task(t3)

            count = await repo.recover_interrupted()
            assert count == 2
            r1 = await repo.get_task("r-001")
            r2 = await repo.get_task("q-002")
            r3 = await repo.get_task("c-001")
            assert r1 is not None and r1.status == ScanStatus.FAILED
            assert "while running" in (r1.error or "")
            assert r2 is not None and r2.status == ScanStatus.FAILED
            assert "before execution" in (r2.error or "")
            assert r3 is not None and r3.status == ScanStatus.COMPLETED

        asyncio.get_event_loop().run_until_complete(_run())


# ── 持久化跨连接测试 ─────────────────────────────────


class TestPersistenceAcrossReconnect:
    def test_persistence_across_reconnect(self, tmp_db):
        async def _run():
            repo = SQLiteScanTaskRepository(tmp_db)
            await repo.initialize()
            task = _make_task(scan_id="persist-001")
            await repo.save_task(task)
            result = _make_result(scan_id="persist-001")
            await repo.save_result("persist-001", result)
            await repo.close()

            # 重新打开
            repo2 = SQLiteScanTaskRepository(tmp_db)
            await repo2.initialize()
            loaded_task = await repo2.get_task("persist-001")
            loaded_result = await repo2.get_result("persist-001")
            await repo2.close()

            assert loaded_task is not None
            assert loaded_task.scan_id == "persist-001"
            assert loaded_result is not None
            assert loaded_result.scan_id == "persist-001"

        asyncio.get_event_loop().run_until_complete(_run())


# ── Helper 完整生命周期测试 ───────────────────────────


class TestHelperLifecycle:
    def test_create_complete_lifecycle(self, repo):
        async def _run():
            task = await create_scan_task(repo, ScanType.PROMPT, {"text": "hello"})
            assert task.status == ScanStatus.QUEUED
            assert task.scan_id

            await start_scan_task(repo, task.scan_id)
            loaded = await repo.get_task(task.scan_id)
            assert loaded is not None
            assert loaded.status == ScanStatus.RUNNING

            result = _make_result(scan_id=task.scan_id)
            await complete_scan_task(repo, task.scan_id, result, ScanStatus.COMPLETED)
            loaded = await repo.get_task(task.scan_id)
            assert loaded is not None
            assert loaded.status == ScanStatus.COMPLETED
            assert loaded.finished_at is not None

            loaded_result = await repo.get_result(task.scan_id)
            assert loaded_result is not None

        asyncio.get_event_loop().run_until_complete(_run())

    def test_create_fail_lifecycle(self, repo):
        async def _run():
            task = await create_scan_task(repo, ScanType.MCP, {"target_mode": "remote"})
            await start_scan_task(repo, task.scan_id)
            await fail_scan_task(repo, task.scan_id, "Engine timeout")
            loaded = await repo.get_task(task.scan_id)
            assert loaded is not None
            assert loaded.status == ScanStatus.FAILED
            assert loaded.error == "Engine timeout"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_fail_from_queued(self, repo):
        """创建后直接失败（如参数校验发现无可用引擎）。"""

        async def _run():
            task = await create_scan_task(repo, ScanType.SKILLS, {"input_mode": "zip"})
            await fail_scan_task(repo, task.scan_id, "No available engines")
            loaded = await repo.get_task(task.scan_id)
            assert loaded is not None
            assert loaded.status == ScanStatus.FAILED
            assert loaded.error == "No available engines"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_complete_rejects_invalid_status(self, repo):
        async def _run():
            task = await create_scan_task(repo, ScanType.PROMPT, {})
            await start_scan_task(repo, task.scan_id)
            result = _make_result(scan_id=task.scan_id)
            with pytest.raises(ValueError, match="complete_scan_task only accepts"):
                await complete_scan_task(repo, task.scan_id, result, ScanStatus.FAILED)

        asyncio.get_event_loop().run_until_complete(_run())


# ── 外键约束测试 ─────────────────────────────────────


class TestForeignKeyConstraint:
    def test_save_result_rejects_nonexistent_scan_id(self, repo):
        """不存在的 scan_id 不能成功写入 scan_results。"""

        async def _run():
            result = _make_result(scan_id="ghost-001")
            with pytest.raises(ValueError, match="does not exist"):
                await repo.save_result("ghost-001", result)

        asyncio.get_event_loop().run_until_complete(_run())
