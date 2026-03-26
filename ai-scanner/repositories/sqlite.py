"""SQLite 任务仓储实现 (Phase 1.2)。"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import aiosqlite

from models_v1 import ScanResult, ScanStatus, ScanTask, ScanType

# ── 合法状态流转表 ──────────────────────────────────────

_VALID_TRANSITIONS: dict[ScanStatus, set[ScanStatus]] = {
    ScanStatus.QUEUED: {ScanStatus.RUNNING, ScanStatus.CANCELLED, ScanStatus.FAILED},
    ScanStatus.RUNNING: {ScanStatus.COMPLETED, ScanStatus.PARTIAL_SUCCESS, ScanStatus.FAILED},
    # 终态不可流转
    ScanStatus.COMPLETED: set(),
    ScanStatus.PARTIAL_SUCCESS: set(),
    ScanStatus.FAILED: set(),
    ScanStatus.CANCELLED: set(),
}

_CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS scan_tasks (
    scan_id     TEXT PRIMARY KEY,
    scan_type   TEXT NOT NULL,
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    started_at  TEXT,
    finished_at TEXT,
    request_meta TEXT,
    error       TEXT
);

CREATE TABLE IF NOT EXISTS scan_results (
    scan_id     TEXT PRIMARY KEY,
    result_json TEXT NOT NULL,
    FOREIGN KEY (scan_id) REFERENCES scan_tasks(scan_id)
);
"""


def _dt_to_str(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.isoformat()


def _str_to_dt(s: str | None) -> datetime | None:
    if s is None:
        return None
    return datetime.fromisoformat(s)


def _row_to_task(row: aiosqlite.Row) -> ScanTask:
    """将数据库行转换为 ScanTask 模型。"""
    return ScanTask(
        scan_id=row[0],
        scan_type=ScanType(row[1]),
        status=ScanStatus(row[2]),
        created_at=_str_to_dt(row[3]),  # type: ignore[arg-type]
        started_at=_str_to_dt(row[4]),
        finished_at=_str_to_dt(row[5]),
        request_meta=json.loads(row[6]) if row[6] else {},
        error=row[7],
    )


class SQLiteScanTaskRepository:
    """基于 SQLite + aiosqlite 的任务仓储。

    - WAL 模式提升并发读性能
    - 自动建表
    - 状态流转守卫
    """

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def initialize(self) -> None:
        """创建目录、打开连接、建表、启用 WAL。"""
        os.makedirs(os.path.dirname(self._db_path), exist_ok=True)
        self._db = await aiosqlite.connect(self._db_path)
        await self._db.execute("PRAGMA journal_mode=WAL")
        await self._db.execute("PRAGMA foreign_keys=ON")
        await self._db.executescript(_CREATE_TABLES_SQL)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    @property
    def db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("Repository not initialized. Call initialize() first.")
        return self._db

    # ── 任务 CRUD ─────────────────────────────────────

    async def save_task(self, task: ScanTask) -> None:
        await self.db.execute(
            """INSERT INTO scan_tasks
               (scan_id, scan_type, status, created_at, started_at, finished_at, request_meta, error)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                task.scan_id,
                task.scan_type.value,
                task.status.value,
                _dt_to_str(task.created_at),
                _dt_to_str(task.started_at),
                _dt_to_str(task.finished_at),
                json.dumps(task.request_meta) if task.request_meta else None,
                task.error,
            ),
        )
        await self.db.commit()

    async def get_task(self, scan_id: str) -> ScanTask | None:
        cursor = await self.db.execute(
            "SELECT scan_id, scan_type, status, created_at, started_at, finished_at, request_meta, error "
            "FROM scan_tasks WHERE scan_id = ?",
            (scan_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return _row_to_task(row)

    async def update_task(self, task: ScanTask) -> None:
        """更新任务。内置状态流转守卫。"""
        current = await self.get_task(task.scan_id)
        if current is None:
            raise ValueError(f"Task {task.scan_id} not found")

        # 状态流转校验
        if task.status != current.status:
            allowed = _VALID_TRANSITIONS.get(current.status, set())
            if task.status not in allowed:
                raise ValueError(
                    f"Invalid status transition: {current.status.value} -> {task.status.value}"
                )

        await self.db.execute(
            """UPDATE scan_tasks
               SET status = ?, started_at = ?, finished_at = ?, request_meta = ?, error = ?
               WHERE scan_id = ?""",
            (
                task.status.value,
                _dt_to_str(task.started_at),
                _dt_to_str(task.finished_at),
                json.dumps(task.request_meta) if task.request_meta else None,
                task.error,
                task.scan_id,
            ),
        )
        await self.db.commit()

    async def list_tasks(self, limit: int = 50, offset: int = 0) -> list[ScanTask]:
        cursor = await self.db.execute(
            "SELECT scan_id, scan_type, status, created_at, started_at, finished_at, request_meta, error "
            "FROM scan_tasks ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
        rows = await cursor.fetchall()
        return [_row_to_task(r) for r in rows]

    # ── 结果 CRUD ─────────────────────────────────────

    async def save_result(self, scan_id: str, result: ScanResult) -> None:
        # 显式校验任务存在性（双重防护：应用层 + 外键约束）
        task = await self.get_task(scan_id)
        if task is None:
            raise ValueError(f"Cannot save result: task {scan_id} does not exist")
        await self.db.execute(
            "INSERT OR REPLACE INTO scan_results (scan_id, result_json) VALUES (?, ?)",
            (scan_id, result.model_dump_json()),
        )
        await self.db.commit()

    async def get_result(self, scan_id: str) -> ScanResult | None:
        cursor = await self.db.execute(
            "SELECT result_json FROM scan_results WHERE scan_id = ?",
            (scan_id,),
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return ScanResult.model_validate_json(row[0])

    # ── 中断恢复 ──────────────────────────────────────

    async def recover_interrupted(self) -> int:
        """将 running/queued 僵尸任务标记为 failed。"""
        now = _dt_to_str(datetime.now(timezone.utc))
        total = 0

        # running → failed
        cursor = await self.db.execute(
            """UPDATE scan_tasks
               SET status = ?, finished_at = ?, error = ?
               WHERE status = ?""",
            (ScanStatus.FAILED.value, now, "Process interrupted while running", ScanStatus.RUNNING.value),
        )
        total += cursor.rowcount

        # queued → failed
        cursor = await self.db.execute(
            """UPDATE scan_tasks
               SET status = ?, finished_at = ?, error = ?
               WHERE status = ?""",
            (ScanStatus.FAILED.value, now, "Process interrupted before execution", ScanStatus.QUEUED.value),
        )
        total += cursor.rowcount

        await self.db.commit()
        return total
