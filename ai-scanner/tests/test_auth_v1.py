"""Phase 1.6/1.8: API Key 鉴权测试。

覆盖：
  A. 鉴权开启时所有 /v1/* 端点拒绝缺失/无效 key
  B. 合法 key 正常放行
  C. 鉴权关闭时无需 key
  D. 错误响应结构为顶层 error + request_id
  E. legacy /api/* 已下线（1.8 后不再暴露）
  F. 非 v1 路径的异常处理行为保持 Starlette 默认格式
"""

from __future__ import annotations

import asyncio
import io
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import config as _config
from api_errors import register_exception_handlers
from auth import require_api_key
from repositories.sqlite import SQLiteScanTaskRepository
from routers.v1_scans import router as v1_scans_router, set_repository as set_scans_repo
from routers.v1_prompt import router as v1_prompt_router, set_repository as set_prompt_repo, set_get_adapter as set_prompt_adapter
from routers.v1_skills import router as v1_skills_router, set_repository as set_skills_repo, set_get_adapter as set_skills_adapter
from routers.v1_mcp import router as v1_mcp_router, set_repository as set_mcp_repo, set_get_adapter as set_mcp_adapter


# ── Helpers ───────────────────────────────────────────


def _make_zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("hello.txt", "hello world")
    return buf.getvalue()


class MockAdapter:
    def __init__(self, name: str):
        self.name = name

    def is_available(self) -> bool:
        return True

    async def scan(self, **kwargs):
        from models import ScannerResult
        return ScannerResult(scanner_name=self.name, is_safe=True, findings=[], duration_ms=5.0)


# ── Fixtures ──────────────────────────────────────────


@pytest.fixture
def tmp_db(tmp_path):
    return str(tmp_path / "test_auth.db")


def _build_app(tmp_db: str) -> tuple[FastAPI, SQLiteScanTaskRepository]:
    """构建包含全部 v1 路由的测试 app。"""
    import uuid
    from starlette.middleware.base import BaseHTTPMiddleware
    from fastapi import Request

    async def _setup():
        repo = SQLiteScanTaskRepository(tmp_db)
        await repo.initialize()
        return repo

    repo = asyncio.get_event_loop().run_until_complete(_setup())

    adapters = {
        "llm_guard": MockAdapter("llm_guard"),
        "nova": MockAdapter("nova"),
        "cisco_skill": MockAdapter("cisco_skill"),
        "cisco_mcp": MockAdapter("cisco_mcp"),
    }

    def get_adapter(name: str):
        return adapters.get(name)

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

    return app, repo


@pytest.fixture
def auth_enabled_app(tmp_db, monkeypatch):
    """API_AUTH_ENABLED=true，API_KEYS={"test-key-1","test-key-2"}。"""
    monkeypatch.setattr(_config, "API_AUTH_ENABLED", True)
    monkeypatch.setattr(_config, "API_KEYS", {"test-key-1", "test-key-2"})
    app, repo = _build_app(tmp_db)
    yield app, repo
    asyncio.get_event_loop().run_until_complete(repo.close())


@pytest.fixture
def auth_disabled_app(tmp_db, monkeypatch):
    """API_AUTH_ENABLED=false。"""
    monkeypatch.setattr(_config, "API_AUTH_ENABLED", False)
    monkeypatch.setattr(_config, "API_KEYS", set())
    app, repo = _build_app(tmp_db)
    yield app, repo
    asyncio.get_event_loop().run_until_complete(repo.close())


# ── A. 鉴权开启：缺失 key 被拒绝 ──────────────────────


class TestAuthEnabledRejectsNoKey:
    """API_AUTH_ENABLED=true 时，所有 /v1/* 端点不带 key 应返回 401 UNAUTHORIZED。"""

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_prompt_no_key_returns_401(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/v1/scans/prompt", json={"text": "hello"})
            assert resp.status_code == 401
            data = resp.json()
            assert data["error"]["code"] == "UNAUTHORIZED"
            assert data["error"]["request_id"] is not None
            assert "X-Request-ID" in resp.headers

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_skills_no_key_returns_401(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            zip_bytes = _make_zip_bytes()
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("test.zip", zip_bytes, "application/zip")},
                )
            assert resp.status_code == 401
            assert resp.json()["error"]["code"] == "UNAUTHORIZED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_mcp_no_key_returns_401(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "http://example.com"},
                )
            assert resp.status_code == 401
            assert resp.json()["error"]["code"] == "UNAUTHORIZED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_scan_no_key_returns_401(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/v1/scans/nonexistent-id")
            assert resp.status_code == 401
            assert resp.json()["error"]["code"] == "UNAUTHORIZED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_get_result_no_key_returns_401(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/v1/scans/nonexistent-id/result")
            assert resp.status_code == 401
            assert resp.json()["error"]["code"] == "UNAUTHORIZED"

        asyncio.get_event_loop().run_until_complete(_run())


# ── B. 鉴权开启：无效 key 被拒绝 ──────────────────────


class TestAuthEnabledRejectsInvalidKey:
    """API_AUTH_ENABLED=true 时，携带不合法 key 应返回 401 INVALID_API_KEY。"""

    @pytest.mark.full_regression
    def test_invalid_key_prompt_returns_401(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/prompt",
                    json={"text": "hello"},
                    headers={"X-API-Key": "wrong-key"},
                )
            assert resp.status_code == 401
            data = resp.json()
            assert data["error"]["code"] == "INVALID_API_KEY"
            assert data["error"]["request_id"] is not None

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_invalid_key_get_scan_returns_401(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(
                    "/v1/scans/some-id",
                    headers={"X-API-Key": "bad-key"},
                )
            assert resp.status_code == 401
            assert resp.json()["error"]["code"] == "INVALID_API_KEY"

        asyncio.get_event_loop().run_until_complete(_run())


# ── C. 鉴权开启：合法 key 放行 ────────────────────────


class TestAuthEnabledAllowsValidKey:
    """API_AUTH_ENABLED=true 时，携带合法 key 应正常进入业务逻辑。"""

    @pytest.mark.full_regression
    def test_valid_key_prompt_proceeds(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/prompt",
                    json={"text": "hello"},
                    headers={"X-API-Key": "test-key-1"},
                )
            # 可用引擎返回结果（200）或无可用引擎返回 503，但不应是 401/403
            assert resp.status_code != 401
            assert resp.status_code != 403

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_valid_key_get_scan_not_found(self, auth_enabled_app):
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(
                    "/v1/scans/nonexistent",
                    headers={"X-API-Key": "test-key-2"},
                )
            # 通过鉴权，进入业务逻辑 → 404 SCAN_NOT_FOUND
            assert resp.status_code == 404
            assert resp.json()["error"]["code"] == "SCAN_NOT_FOUND"

        asyncio.get_event_loop().run_until_complete(_run())


# ── D. 鉴权关闭：无需 key 直接放行 ───────────────────


class TestAuthDisabledAllowsNoKey:
    """API_AUTH_ENABLED=false 时，所有 /v1/* 无需 key 直接放行。"""

    @pytest.mark.full_regression
    def test_no_key_prompt_allowed_when_auth_disabled(self, auth_disabled_app):
        app, repo = auth_disabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/v1/scans/prompt", json={"text": "hello"})
            # 无需 key，不应返回 401
            assert resp.status_code != 401

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_no_key_get_scan_allowed_when_auth_disabled(self, auth_disabled_app):
        app, repo = auth_disabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/v1/scans/nonexistent")
            # 应进入业务逻辑 → 404，而不是 401
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())


# ── E. 错误结构与 request_id ───────────────────────────


class TestErrorStructureAndRequestID:
    """所有 /v1/* 错误响应必须满足顶层 error 结构，且含 request_id。"""

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_error_response_has_top_level_error_key(self, auth_disabled_app):
        app, repo = auth_disabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/v1/scans/nonexistent")
            assert resp.status_code == 404
            data = resp.json()
            assert "error" in data
            assert "detail" not in data
            assert data["error"]["code"] == "SCAN_NOT_FOUND"
            assert data["error"]["message"] is not None
            assert data["error"]["request_id"] is not None

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_request_id_in_response_header(self, auth_disabled_app):
        app, repo = auth_disabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/v1/scans/nonexistent")
            assert "X-Request-ID" in resp.headers
            assert resp.headers["X-Request-ID"].startswith("req_")

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_request_id_propagated_from_header(self, auth_disabled_app):
        """调用方传入 X-Request-ID 时，响应头和 error.request_id 应回显相同值。"""
        app, repo = auth_disabled_app

        async def _run():
            custom_id = "req_custom123"
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(
                    "/v1/scans/nonexistent",
                    headers={"X-Request-ID": custom_id},
                )
            assert resp.headers["X-Request-ID"] == custom_id
            assert resp.json()["error"]["request_id"] == custom_id

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_scan_id_in_error_when_applicable(self, auth_disabled_app):
        """SCAN_NOT_FOUND 错误中 error.scan_id 应回填 scan_id。"""
        app, repo = auth_disabled_app

        async def _run():
            target_id = "test-scan-123"
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get(f"/v1/scans/{target_id}")
            data = resp.json()
            assert data["error"]["scan_id"] == target_id

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_401_error_has_no_detail_wrapper(self, auth_enabled_app):
        """401 响应不应有 detail 包裹层。"""
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/v1/scans/anything")
            assert resp.status_code == 401
            data = resp.json()
            assert "error" in data
            assert "detail" not in data

        asyncio.get_event_loop().run_until_complete(_run())


# ── F. legacy /api/* 已下线 + 非 v1 异常处理行为 ──────


class TestLegacyRoutesRemoved:
    """Phase 1.8: legacy /api/* 路径已从运行时移除；
    同时验证异常处理器对非 v1 路径仍保持 Starlette 默认格式。"""

    @pytest.mark.full_regression
    def test_legacy_health_returns_404_after_removal(self, auth_enabled_app):
        """1.8 后 /api/health 不再注册，应返回 404。"""
        app, repo = auth_enabled_app

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/api/health")
            # legacy 路由已下线
            assert resp.status_code == 404

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_legacy_http_exception_preserves_detail_format(self):
        """legacy HTTPException 应保持 Starlette 默认结构 {"detail": ...}，不应被包装成顶层 error。"""
        from fastapi import FastAPI, HTTPException

        mini_app = FastAPI()
        register_exception_handlers(mini_app)

        @mini_app.get("/api/task/{task_id}")
        async def _fake_legacy_route(task_id: str):
            raise HTTPException(404, "任务不存在")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=mini_app), base_url="http://test") as client:
                resp = await client.get("/api/task/nonexistent")
            assert resp.status_code == 404
            data = resp.json()
            # legacy 格式：{"detail": "..."}, 不应有顶层 "error" 键
            assert "error" not in data
            assert data["detail"] == "任务不存在"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_legacy_validation_error_preserves_detail_format(self):
        """legacy 请求校验错误应保持 FastAPI 默认结构 {"detail": [...]},不应被包装成顶层 error。"""
        from fastapi import FastAPI

        mini_app = FastAPI()
        register_exception_handlers(mini_app)

        @mini_app.get("/api/tasks")
        async def _fake_legacy_list(limit: int = 50):
            return []

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=mini_app), base_url="http://test") as client:
                resp = await client.get("/api/tasks", params={"limit": "bad"})
            assert resp.status_code == 422
            data = resp.json()
            # legacy 格式：{"detail": [...]}, 不应有顶层 "error" 键
            assert "error" not in data
            assert "detail" in data

        asyncio.get_event_loop().run_until_complete(_run())


# ── G. startup fail-fast 测试 ─────────────────────────


class TestStartupFailFast:
    """API_AUTH_ENABLED=true 且 API_KEYS 为空时，服务启动必须直接失败。"""

    @pytest.mark.full_regression
    def test_startup_raises_when_auth_enabled_and_keys_empty(self, monkeypatch):
        """验证真实 startup 路径：API_AUTH_ENABLED=true + API_KEYS 空 -> RuntimeError。"""
        import config
        import main as _main

        monkeypatch.setattr(config, "API_AUTH_ENABLED", True)
        monkeypatch.setattr(config, "API_KEYS", set())

        with pytest.raises(RuntimeError, match="API_AUTH_ENABLED=true but API_KEYS is empty"):
            asyncio.get_event_loop().run_until_complete(_main.startup())
