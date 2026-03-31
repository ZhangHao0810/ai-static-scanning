"""Phase 1.8: legacy /api/* 路由下线验证。

直接基于 main.app（真实运行时入口）做两类验证：
  1. 路由注册检查：main.app.router.routes 中不存在任何 /api/* 路径
  2. 请求级检查：对真实 main.app 发请求，所有 legacy 端点返回 404

使用真实 main.app 的目的：
  若有人误把 legacy router 重新注册回 main.py，这组测试将立即失败，
  从而形成对 1.8 核心交付物（运行时入口不再暴露 legacy /api/*）的防回归保护。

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

from httpx import ASGITransport, AsyncClient


# ── Helper ────────────────────────────────────────────


def _collect_route_paths(app) -> list[str]:
    """收集 app.router.routes 中所有已注册路由的 path（扁平列表）。"""
    from starlette.routing import Route, Mount

    paths = []
    for route in app.router.routes:
        if isinstance(route, Route):
            paths.append(route.path)
        elif isinstance(route, Mount):
            prefix = route.path or ""
            for sub in getattr(route, "routes", []):
                if isinstance(sub, Route):
                    paths.append(prefix + sub.path)
    return paths


# ── 一：路由注册检查 ─────────────────────────────────────


class TestMainAppRouteRegistration:
    """直接检查 main.app 路由注册表。
    任何误将 legacy router 重新注册进 main.py 的改动，都会被此类立即捕获。"""

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_no_api_prefix_routes_in_main_app(self):
        """main.app.router.routes 中不应存在任何 /api/* 路径（legacy 已全部移除）。"""
        import main

        paths = _collect_route_paths(main.app)
        api_paths = [p for p in paths if p.startswith("/api/") or p == "/api"]
        assert api_paths == [], (
            f"Unexpected /api/* routes still registered in main.app: {api_paths}\n"
            "This likely means a legacy router was mistakenly re-added to main.py."
        )

    @pytest.mark.full_regression
    def test_v1_routes_present_in_main_app(self):
        """/v1/* 路由在 main.app 中仍应存在（确认主线未被误删）。"""
        import main

        paths = _collect_route_paths(main.app)
        v1_paths = [p for p in paths if p.startswith("/v1/")]
        assert len(v1_paths) > 0, (
            f"No /v1/* routes found in main.app. Registered paths: {paths}"
        )


# ── 二：请求级 404 验证 ───────────────────────────────────


class TestMainAppLegacyRoutesReturn404:
    """对真实 main.app 发 HTTP 请求，所有 legacy /api/* 端点应返回 404。
    路由未注册时 FastAPI 在匹配阶段直接返回 404，无需 startup 事件完成。"""

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_api_health_returns_404_on_main_app(self):
        """GET /api/health 在 main.app 上应返回 404（已下线）。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.get("/api/health")
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scanners_returns_404_on_main_app(self):
        """GET /api/scanners 在 main.app 上应返回 404。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.get("/api/scanners")
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_task_id_returns_404_on_main_app(self):
        """GET /api/task/{id} 在 main.app 上应返回 404。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.get("/api/task/some-task-id")
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_tasks_returns_404_on_main_app(self):
        """GET /api/tasks 在 main.app 上应返回 404。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.get("/api/tasks")
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_prompt_returns_404_on_main_app(self):
        """POST /api/scan/prompt 在 main.app 上应返回 404。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.post("/api/scan/prompt", json={"text": "hello"})
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_prompt_file_returns_404_on_main_app(self):
        """POST /api/scan/prompt/file 在 main.app 上应返回 404。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.post("/api/scan/prompt/file")
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_skills_returns_404_on_main_app(self):
        """POST /api/scan/skills 在 main.app 上应返回 404。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.post("/api/scan/skills")
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_mcp_remote_returns_404_on_main_app(self):
        """POST /api/scan/mcp/remote 在 main.app 上应返回 404。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.post("/api/scan/mcp/remote", json={"server_url": "http://example.com"})
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_api_scan_mcp_package_returns_404_on_main_app(self):
        """POST /api/scan/mcp/package 在 main.app 上应返回 404。"""
        import main

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
                resp = await client.post("/api/scan/mcp/package")
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())
