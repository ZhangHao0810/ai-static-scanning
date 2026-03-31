"""Phase 1.8: legacy /api/* 路由下线验证。

断言所有曾经存在的 legacy /api/* 端点在当前运行时已不再注册，
HTTP 请求应返回 404（路由未找到），而非业务响应。

覆盖端点：
  - GET  /api/health
  - GET  /api/scanners
  - GET  /api/task/{id}
  - GET  /api/tasks
  - POST /api/scan/prompt
  - POST /api/scan/prompt/file
  - POST /api/scan/skills
  - POST /api/scan/mcp/remote
  - POST /api/scan/mcp/package
"""

from __future__ import annotations

import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import config as _config
from api_errors import register_exception_handlers
from repositories.sqlite import SQLiteScanTaskRepository
from routers.v1_scans import router as v1_scans_router, set_repository as set_scans_repo
from routers.v1_prompt import router as v1_prompt_router, set_repository as set_prompt_repo, set_get_adapter as set_prompt_adapter
from routers.v1_skills import router as v1_skills_router, set_repository as set_skills_repo, set_get_adapter as set_skills_adapter
from routers.v1_mcp import router as v1_mcp_router, set_repository as set_mcp_repo, set_get_adapter as set_mcp_adapter


# ── Fixture ───────────────────────────────────────────


@pytest.fixture
def v1_only_app(tmp_path, monkeypatch):
    """仅包含 /v1/* 路由的测试 app（无 legacy /api/* 路由）。"""
    import uuid
    from starlette.middleware.base import BaseHTTPMiddleware
    from fastapi import Request

    monkeypatch.setattr(_config, "API_AUTH_ENABLED", False)
    monkeypatch.setattr(_config, "API_KEYS", set())

    async def _setup():
        repo = SQLiteScanTaskRepository(str(tmp_path / "test_legacy_removed.db"))
        await repo.initialize()
        return repo

    repo = asyncio.get_event_loop().run_until_complete(_setup())

    def get_adapter(name: str):
        return None

    set_scans_repo(repo)
    set_prompt_repo(repo)
    set_prompt_adapter(get_adapter)
    set_skills_repo(repo)
    set_skills_adapter(get_adapter)
    set_mcp_repo(repo)
    set_mcp_adapter(get_adapter)

    app = FastAPI()

    class _RequestIDMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
            request.state.request_id = request_id
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response

    app.add_middleware(_RequestIDMiddleware)
    register_exception_handlers(app)

    app.include_router(v1_scans_router)
    app.include_router(v1_prompt_router)
    app.include_router(v1_skills_router)
    app.include_router(v1_mcp_router)

    yield app
    asyncio.get_event_loop().run_until_complete(repo.close())


# ── Helper ────────────────────────────────────────────


def _assert_404(resp) -> None:
    assert resp.status_code == 404, (
        f"Expected 404 (route not registered), got {resp.status_code}: {resp.text}"
    )


# ── Tests ─────────────────────────────────────────────


class TestLegacyRoutesReturn404:
    """所有曾经存在的 legacy /api/* 端点在 1.8 后应返回 404。"""

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_api_health_returns_404(self, v1_only_app):
        """GET /api/health 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.get("/api/health")
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scanners_returns_404(self, v1_only_app):
        """GET /api/scanners 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.get("/api/scanners")
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_task_id_returns_404(self, v1_only_app):
        """GET /api/task/{id} 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.get("/api/task/some-task-id")
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_tasks_returns_404(self, v1_only_app):
        """GET /api/tasks 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.get("/api/tasks")
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_prompt_returns_404(self, v1_only_app):
        """POST /api/scan/prompt 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.post("/api/scan/prompt", json={"text": "hello"})
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_prompt_file_returns_404(self, v1_only_app):
        """POST /api/scan/prompt/file 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.post("/api/scan/prompt/file")
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_skills_returns_404(self, v1_only_app):
        """POST /api/scan/skills 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.post("/api/scan/skills")
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_mcp_remote_returns_404(self, v1_only_app):
        """POST /api/scan/mcp/remote 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.post("/api/scan/mcp/remote", json={"server_url": "http://example.com"})
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_mcp_package_returns_404(self, v1_only_app):
        """POST /api/scan/mcp/package 已下线。"""
        async def _run():
            async with AsyncClient(transport=ASGITransport(app=v1_only_app), base_url="http://test") as client:
                resp = await client.post("/api/scan/mcp/package")
            _assert_404(resp)

        asyncio.get_event_loop().run_until_complete(_run())
