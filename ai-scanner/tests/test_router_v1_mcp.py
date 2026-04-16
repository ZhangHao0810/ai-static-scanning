"""Phase 1.5: POST /v1/scans/mcp 路由测试。

覆盖：
  A. 请求与输入校验
  B. URL 安全
  C. 异步任务
  D. 引擎选择与聚合
  E. 引擎参数透传
"""

from __future__ import annotations

import asyncio
import json
import sys
import os
from typing import Any
from unittest.mock import patch, AsyncMock, MagicMock

import pytest
from httpx import AsyncClient, ASGITransport

# 确保 ai-scanner 目录在路径中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import path_setup
path_setup.setup()

from models import ScannerResult, UnifiedFinding as LegacyFinding
from models import SeverityLevel as LegacySeverityLevel
from models_v1 import ScanStatus, ScanType, EngineName, EngineStatus


# ── Mock 适配器 ────────────────────────────────────────


class MockAdapter:
    """可配置的 Mock 适配器。"""

    def __init__(self, name: str, available: bool = True, result: ScannerResult | None = None):
        self.name = name
        self._available = available
        self._result = result or ScannerResult(
            scanner_name=name,
            is_safe=True,
            findings=[],
            duration_ms=10.0,
        )

    def is_available(self) -> bool:
        return self._available

    async def scan(self, **kwargs) -> ScannerResult:
        return self._result


class SlowAdapter:
    """超时模拟适配器。"""

    def __init__(self, name: str, delay: float = 10.0):
        self.name = name
        self._delay = delay

    def is_available(self) -> bool:
        return True

    async def scan(self, **kwargs) -> ScannerResult:
        await asyncio.sleep(self._delay)
        return ScannerResult(
            scanner_name=self.name,
            is_safe=True,
            findings=[],
            duration_ms=self._delay * 1000,
        )


class ErrorAdapter:
    """抛异常的 Mock 适配器。"""

    def __init__(self, name: str, error_message: str = "Scan failed"):
        self.name = name
        self._error_message = error_message

    def is_available(self) -> bool:
        return True

    async def scan(self, **kwargs) -> ScannerResult:
        raise RuntimeError(self._error_message)


class KwargsCapturingAdapter:
    """记录 scan() 调用参数的适配器。"""

    def __init__(self, name: str):
        self.name = name
        self.captured_kwargs: dict[str, Any] = {}

    def is_available(self) -> bool:
        return True

    async def scan(self, **kwargs) -> ScannerResult:
        self.captured_kwargs = kwargs
        return ScannerResult(
            scanner_name=self.name,
            is_safe=True,
            findings=[],
            duration_ms=5.0,
        )


# ── App 工厂 ──────────────────────────────────────────


async def _setup_app(adapters: dict[str, Any] | None = None):
    """创建测试用 FastAPI app，直接注入仓储和 mock 适配器（不依赖 startup 事件）。"""
    import tempfile
    from fastapi import FastAPI
    from api_errors import register_exception_handlers
    from repositories.sqlite import SQLiteScanTaskRepository
    from routers.v1_mcp import router as mcp_router, set_repository, set_get_adapter
    from routers.v1_scans import router as scans_router, set_repository as set_scans_repo

    _adapters = adapters or {}

    def get_adapter(name: str):
        return _adapters.get(name)

    # 使用真实临时文件（避免 :memory: 路径处理问题）
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".db", prefix="test_mcp_")
    os.close(tmp_fd)
    repo = SQLiteScanTaskRepository(tmp_path)
    await repo.initialize()

    # 注入全局依赖（在 include_router 之前，确保路由处理时已可用）
    set_repository(repo)
    set_get_adapter(get_adapter)
    set_scans_repo(repo)

    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(mcp_router)
    app.include_router(scans_router)

    return app, repo


def _make_app(adapters: dict[str, Any] | None = None):
    """同步包装，在当前事件循环中完成应用初始化。"""
    return asyncio.get_event_loop().run_until_complete(_setup_app(adapters))


_PUBLIC_URL = "http://8.8.8.8:9090"
_PUBLIC_URL_2 = "https://example.com:8080"


async def _poll_until_done(client: AsyncClient, scan_id: str, max_attempts: int = 20) -> dict:
    """轮询 GET /v1/scans/{scan_id} 直到状态不为 queued/running。"""
    for _ in range(max_attempts):
        resp = await client.get(f"/v1/scans/{scan_id}")
        data = resp.json()
        status = data.get("status")
        if status not in ("queued", "running"):
            return data
        await asyncio.sleep(0.05)
    return data


# ══════════════════════════════════════════════════════
# A. 请求与输入校验
# ══════════════════════════════════════════════════════


class TestRequestValidation:
    """A. 请求与输入校验"""

    def test_target_mode_not_remote_returns_unsupported(self):
        """target_mode != remote -> UNSUPPORTED_TARGET_MODE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "stdio", "server_url": _PUBLIC_URL},
                )
                assert resp.status_code == 400
                assert resp.json()["error"]["code"] == "UNSUPPORTED_TARGET_MODE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_target_mode_static_returns_unsupported(self):
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "static", "server_url": _PUBLIC_URL},
                )
                assert resp.status_code == 400
                assert resp.json()["error"]["code"] == "UNSUPPORTED_TARGET_MODE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_missing_target_mode_returns_missing_required_field(self):
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"server_url": _PUBLIC_URL},
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "MISSING_REQUIRED_FIELD"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_missing_server_url_returns_missing_required_field(self):
        """缺少 server_url -> MISSING_REQUIRED_FIELD"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote"},
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "MISSING_REQUIRED_FIELD"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_empty_server_url_returns_missing_required_field(self):
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "  "},
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "MISSING_REQUIRED_FIELD"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_false_returns_invalid_field_value(self):
        """async=false -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": False},
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_false_string_returns_invalid_field_value(self):
        """async="false" -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": "false"},
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_0_returns_invalid_field_value(self):
        """async="0" -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": "0"},
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_abc_returns_invalid_field_value(self):
        """async="abc" -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": "abc"},
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_true_is_accepted(self):
        """async=true -> 允许（返回 202）"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            with patch("url_security.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("8.8.8.8", None))]):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": True},
                    )
                    assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    def test_unsupported_engine_returns_error(self):
        """不支持的引擎 -> UNSUPPORTED_ENGINE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["llm_guard"],
                    },
                )
                assert resp.status_code == 400
                assert resp.json()["error"]["code"] == "UNSUPPORTED_ENGINE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_unknown_engine_returns_error(self):
        """未知引擎名 -> UNSUPPORTED_ENGINE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["fake_engine"],
                    },
                )
                assert resp.status_code == 400
                assert resp.json()["error"]["code"] == "UNSUPPORTED_ENGINE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engines_deduplication(self):
        """重复引擎去重后仍正常处理"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            with patch("url_security.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("8.8.8.8", None))]):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/mcp",
                        json={
                            "target_mode": "remote",
                            "server_url": _PUBLIC_URL,
                            "engines": ["mcp_scanner", "mcp_scanner"],
                        },
                    )
                    assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_options_array_returns_invalid(self):
        """engine_options=[] -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engine_options": [],
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_options_string_returns_invalid(self):
        """engine_options="abc" -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engine_options": "abc",
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_options_object_is_accepted(self):
        """engine_options={} -> 正常"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            with patch("url_security.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("8.8.8.8", None))]):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/mcp",
                        json={
                            "target_mode": "remote",
                            "server_url": _PUBLIC_URL,
                            "engine_options": {},
                        },
                    )
                    assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    def test_invalid_json_body_returns_error(self):
        """非 JSON 请求体 -> INVALID_REQUEST_BODY"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    content=b"not json",
                    headers={"Content-Type": "application/json"},
                )
                assert resp.status_code == 400

        asyncio.get_event_loop().run_until_complete(_run())

    def test_all_engines_unavailable_returns_503(self):
        """所有请求引擎均不可用 -> 503 ENGINE_UNAVAILABLE"""
        adapter = MockAdapter("cisco_mcp", available=False)
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                    },
                )
                assert resp.status_code == 503
                assert resp.json()["error"]["code"] == "ENGINE_UNAVAILABLE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_no_adapters_registered_returns_503(self):
        """无适配器注册 -> 503 ENGINE_UNAVAILABLE"""
        app, _ = _make_app({})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL},
                )
                assert resp.status_code == 503
                assert resp.json()["error"]["code"] == "ENGINE_UNAVAILABLE"

        asyncio.get_event_loop().run_until_complete(_run())


# ══════════════════════════════════════════════════════
# B. URL 安全
# ══════════════════════════════════════════════════════


class TestURLSecurity:
    """B. URL 安全校验"""

    @pytest.mark.full_regression
    def test_invalid_url_no_scheme_returns_invalid_url(self):
        """没有 scheme 的 URL -> INVALID_URL"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "not-a-url"},
                )
                assert resp.status_code == 400
                assert resp.json()["error"]["code"] == "INVALID_URL"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_invalid_url_empty_hostname_returns_invalid_url(self):
        """空 hostname -> INVALID_URL"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "http://"},
                )
                assert resp.status_code == 400
                assert resp.json()["error"]["code"] == "INVALID_URL"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_unsupported_scheme_ftp_returns_error(self):
        """ftp:// scheme -> UNSUPPORTED_URL_SCHEME"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "ftp://example.com/mcp"},
                )
                assert resp.status_code == 400
                assert resp.json()["error"]["code"] == "UNSUPPORTED_URL_SCHEME"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_unsupported_scheme_file_returns_error(self):
        """file:// scheme -> UNSUPPORTED_URL_SCHEME"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "file:///etc/passwd"},
                )
                assert resp.status_code == 400
                assert resp.json()["error"]["code"] == "UNSUPPORTED_URL_SCHEME"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_localhost_hostname_is_blocked(self):
        """localhost -> PRIVATE_NETWORK_BLOCKED, 403"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "http://localhost:8080/mcp"},
                )
                assert resp.status_code == 403
                assert resp.json()["error"]["code"] == "PRIVATE_NETWORK_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_loopback_ipv4_is_blocked(self):
        """127.0.0.1 -> PRIVATE_NETWORK_BLOCKED, 403"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "http://127.0.0.1:8080/mcp"},
                )
                assert resp.status_code == 403
                assert resp.json()["error"]["code"] == "PRIVATE_NETWORK_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_loopback_ipv6_is_blocked(self):
        """::1 -> PRIVATE_NETWORK_BLOCKED, 403"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "http://[::1]:8080/mcp"},
                )
                assert resp.status_code == 403
                assert resp.json()["error"]["code"] == "PRIVATE_NETWORK_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_private_ip_192_168_is_blocked(self):
        """192.168.x.x -> PRIVATE_NETWORK_BLOCKED, 403"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "http://192.168.1.1:8080/mcp"},
                )
                assert resp.status_code == 403
                assert resp.json()["error"]["code"] == "PRIVATE_NETWORK_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_private_ip_10_x_is_blocked(self):
        """10.x.x.x -> PRIVATE_NETWORK_BLOCKED, 403"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "http://10.0.0.1/mcp"},
                )
                assert resp.status_code == 403
                assert resp.json()["error"]["code"] == "PRIVATE_NETWORK_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_private_ip_172_16_is_blocked(self):
        """172.16.x.x -> PRIVATE_NETWORK_BLOCKED, 403"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": "http://172.16.0.1/mcp"},
                )
                assert resp.status_code == 403
                assert resp.json()["error"]["code"] == "PRIVATE_NETWORK_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_domain_resolving_to_private_ip_is_blocked(self):
        """域名解析到私网 -> SSRF_BLOCKED, 403"""
        app, _ = _make_app({"cisco_mcp": MockAdapter("cisco_mcp")})

        async def _run():
            # mock DNS 解析返回私网地址
            mock_addrinfo = [(2, 1, 6, "", ("192.168.1.1", None))]
            with patch("url_security.socket.getaddrinfo", return_value=mock_addrinfo):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": "http://internal.corp.com/mcp"},
                    )
                    assert resp.status_code == 403
                    assert resp.json()["error"]["code"] == "SSRF_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_domain_resolving_to_loopback_is_blocked(self):
        """域名解析到 127.0.0.1 -> SSRF_BLOCKED, 403"""
        app, _ = _make_app({"cisco_mcp": MockAdapter("cisco_mcp")})

        async def _run():
            mock_addrinfo = [(2, 1, 6, "", ("127.0.0.1", None))]
            with patch("url_security.socket.getaddrinfo", return_value=mock_addrinfo):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": "http://evil.com/mcp"},
                    )
                    assert resp.status_code == 403
                    assert resp.json()["error"]["code"] == "SSRF_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_public_url_is_accepted(self):
        """公网合法 URL 可通过（8.8.8.8 是公网地址）"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL},
                )
                assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_public_domain_with_public_dns_is_accepted(self):
        """公网域名解析到公网 IP -> 通过"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            # mock DNS 解析返回公网地址
            mock_addrinfo = [(2, 1, 6, "", ("93.184.216.34", None))]
            with patch("url_security.socket.getaddrinfo", return_value=mock_addrinfo):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": "http://example.com/mcp"},
                    )
                    assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_benchmark_proxy_dns_is_allowed_when_opted_in(self):
        """显式开启开关时，198.18.0.0/15 的 benchmark 代理 DNS 可通过。"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            mock_addrinfo = [(2, 1, 6, "", ("198.18.0.97", None))]
            with patch.dict("os.environ", {"URL_SECURITY_ALLOW_BENCHMARK_DNS": "true"}):
                with patch("url_security.socket.getaddrinfo", return_value=mock_addrinfo):
                    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                        resp = await client.post(
                            "/v1/scans/mcp",
                            json={"target_mode": "remote", "server_url": "https://public-mcp.example/mcp"},
                        )
                        assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_dns_resolution_failure_returns_invalid_url(self):
        """DNS 解析失败 -> fail-closed, 返回 400 INVALID_URL"""
        import socket as _socket
        app, _ = _make_app({"cisco_mcp": MockAdapter("cisco_mcp")})

        async def _run():
            with patch("url_security.socket.getaddrinfo", side_effect=_socket.gaierror("name resolution failed")):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": "http://unresolvable-host.example.invalid/mcp"},
                    )
                    assert resp.status_code == 400
                    assert resp.json()["error"]["code"] == "INVALID_URL"

        asyncio.get_event_loop().run_until_complete(_run())


# ══════════════════════════════════════════════════════
# C. 异步任务
# ══════════════════════════════════════════════════════


class TestAsyncTask:
    """C. 异步任务"""

    def test_returns_202_with_task_response(self):
        """202 返回 TaskResponse"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL},
                )
                assert resp.status_code == 202
                data = resp.json()
                assert "scan_id" in data
                assert data["scan_type"] == "mcp"
                assert data["status"] == "queued"
                assert "GET /v1/scans/" in data["message"]

        asyncio.get_event_loop().run_until_complete(_run())

    def test_completed_task_is_queryable(self):
        """后台完成后状态可查询"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL},
                )
                scan_id = resp.json()["scan_id"]
                task = await _poll_until_done(client, scan_id)
                assert task["status"] in ("completed", "partial_success", "failed")

        asyncio.get_event_loop().run_until_complete(_run())

    def test_completed_result_is_queryable(self):
        """完成后结果可通过 GET /v1/scans/{id}/result 查询"""
        from models import UnifiedFinding as LF
        from models import SeverityLevel as LegacySev

        finding = LF(
            rule_id="test-rule",
            title="Test Finding",
            description="A test finding",
            severity=LegacySev.HIGH,
            category="test",
            source_scanner="cisco_mcp",
        )
        result = ScannerResult(
            scanner_name="cisco_mcp",
            is_safe=False,
            findings=[finding],
            duration_ms=15.0,
        )
        adapter = MockAdapter("cisco_mcp", result=result)
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL},
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                assert result_resp.status_code == 200
                result_data = result_resp.json()
                assert result_data["scan_type"] == "mcp"
                assert result_data["findings"] is not None

        asyncio.get_event_loop().run_until_complete(_run())

    def test_partial_success_when_one_engine_fails(self):
        """部分引擎失败时结果为 partial_success"""
        mcp_adapter = MockAdapter("cisco_mcp")
        nova_adapter = ErrorAdapter("nova", "nova scan error")
        app, _ = _make_app({"cisco_mcp": mcp_adapter, "nova": nova_adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner", "nova"],
                    },
                )
                scan_id = resp.json()["scan_id"]
                task = await _poll_until_done(client, scan_id)
                assert task["status"] == "partial_success"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_all_failed_marks_task_as_failed(self):
        """所有引擎失败 -> 任务状态为 failed"""
        error_adapter = ErrorAdapter("cisco_mcp", "scan error")
        app, _ = _make_app({"cisco_mcp": error_adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                    },
                )
                scan_id = resp.json()["scan_id"]
                task = await _poll_until_done(client, scan_id)
                assert task["status"] == "failed"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_timeout_marks_result_failed(self):
        """引擎超时后结果不为 completed（timeout -> engine error -> partial or failed）"""
        slow = SlowAdapter("cisco_mcp", delay=10.0)
        app, _ = _make_app({"cisco_mcp": slow})

        async def _run():
            with patch("routers.v1_mcp._config.SCAN_TIMEOUT", 0.1):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/mcp",
                        json={
                            "target_mode": "remote",
                            "server_url": _PUBLIC_URL,
                            "engines": ["mcp_scanner"],
                        },
                    )
                    scan_id = resp.json()["scan_id"]
                    task = await _poll_until_done(client, scan_id)
                    assert task["status"] == "failed"

        asyncio.get_event_loop().run_until_complete(_run())


# ══════════════════════════════════════════════════════
# D. 引擎选择与聚合
# ══════════════════════════════════════════════════════


class TestEngineSelection:
    """D. 引擎选择与聚合"""

    def test_default_uses_available_engines(self):
        """未传 engines -> 使用可用引擎"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL},
                )
                assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    def test_explicit_unavailable_engine_generates_synthetic_result(self):
        """显式指定不可用引擎 -> synthetic UNAVAILABLE + 任务可完成"""
        mcp_adapter = MockAdapter("cisco_mcp")
        nova_adapter = MockAdapter("nova", available=False)
        app, _ = _make_app({"cisco_mcp": mcp_adapter, "nova": nova_adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner", "nova"],
                    },
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result_data = result_resp.json()
                engine_results = result_data.get("engine_results", [])
                nova_result = next((r for r in engine_results if r["engine"] == "nova"), None)
                assert nova_result is not None
                assert nova_result["status"] == "unavailable"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_mcp_scanner_name_maps_to_cisco_mcp(self):
        """mcp_scanner 命名正确映射到内部适配器 cisco_mcp"""
        capturing = KwargsCapturingAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": capturing})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
                # 确认适配器被调用（有 captured_kwargs）
                assert "server_url" in capturing.captured_kwargs
                assert capturing.captured_kwargs["server_url"] == _PUBLIC_URL

        asyncio.get_event_loop().run_until_complete(_run())

    def test_aggregation_uses_scan_summary_compute(self):
        """聚合语义来自 ScanSummary.compute()"""
        from models import UnifiedFinding as LF
        from models import SeverityLevel as LegacySev

        finding = LF(
            rule_id="mcp-vuln",
            title="MCP Vuln",
            description="desc",
            severity=LegacySev.HIGH,
            category="mcp",
            source_scanner="cisco_mcp",
        )
        result = ScannerResult(
            scanner_name="cisco_mcp",
            is_safe=False,
            findings=[finding],
            duration_ms=10.0,
        )
        adapter = MockAdapter("cisco_mcp", result=result)
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                    },
                )
                scan_id = resp.json()["scan_id"]
                task = await _poll_until_done(client, scan_id)
                assert task["status"] == "completed"

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                data = result_resp.json()
                assert data["summary"]["overall_safe"] is False
                assert data["summary"]["total_findings"] == 1

        asyncio.get_event_loop().run_until_complete(_run())

    def test_no_findings_marks_overall_safe(self):
        """无 findings -> overall_safe=True"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                data = result_resp.json()
                assert data["summary"]["overall_safe"] is True

        asyncio.get_event_loop().run_until_complete(_run())


# ══════════════════════════════════════════════════════
# E. 引擎参数透传
# ══════════════════════════════════════════════════════


class TestEngineOptions:
    """E. 引擎参数透传"""

    def test_mcp_scanner_analyzers_passthrough(self):
        """mcp_scanner.analyzers 透传"""
        capturing = KwargsCapturingAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": capturing})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                        "engine_options": {
                            "mcp_scanner": {"analyzers": ["llm", "behavioral"]}
                        },
                    },
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
                assert capturing.captured_kwargs.get("analyzers") == ["llm", "behavioral"]

        asyncio.get_event_loop().run_until_complete(_run())

    def test_mcp_scanner_scan_tools_passthrough(self):
        """scan_tools 透传到适配器"""
        capturing = KwargsCapturingAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": capturing})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                        "engine_options": {
                            "mcp_scanner": {
                                "scan_tools": True,
                                "scan_prompts": False,
                                "scan_resources": True,
                            }
                        },
                    },
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
                assert capturing.captured_kwargs.get("scan_tools") is True
                assert capturing.captured_kwargs.get("scan_prompts") is False
                assert capturing.captured_kwargs.get("scan_resources") is True

        asyncio.get_event_loop().run_until_complete(_run())

    def test_nova_as_supplementary_engine(self):
        """nova 作为补扫引擎接入"""
        mcp_adapter = MockAdapter("cisco_mcp")
        nova_adapter = MockAdapter("nova")
        app, _ = _make_app({"cisco_mcp": mcp_adapter, "nova": nova_adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner", "nova"],
                    },
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                task = await _poll_until_done(client, scan_id)
                assert task["status"] in ("completed", "partial_success")

        asyncio.get_event_loop().run_until_complete(_run())

    def test_include_raw_results_returns_raw_data(self):
        """include_raw_results=true -> 结果中包含 raw_results"""
        result = ScannerResult(
            scanner_name="cisco_mcp",
            is_safe=True,
            findings=[],
            duration_ms=10.0,
            metadata={
                "raw_result": {
                    "transport_types": ["streamable_http"],
                    "endpoints": [{"url": "https://example.com/mcp", "type": "streamable_http"}],
                    "tools": [{"name": "echo_text"}],
                    "prompts": [{"name": "summarize_input"}],
                    "resources": [{"uri": "demo://server-info"}],
                    "errors": [],
                }
            },
        )
        adapter = MockAdapter("cisco_mcp", result=result)
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                        "include_raw_results": True,
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                data = result_resp.json()
                assert data.get("raw_results") is not None
                assert "mcp_scanner" in data["raw_results"]
                assert data["raw_results"]["mcp_scanner"]["metadata"]["raw_result"]["tools"][0]["name"] == "echo_text"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_include_raw_results_false_omits_raw_data(self):
        """include_raw_results=false -> 结果中不返回 raw_results"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner"],
                        "include_raw_results": False,
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                data = result_resp.json()
                assert data.get("raw_results") is None

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_results_include_mcp_inventory_summary(self):
        """MCP inventory 摘要应出现在 engine_results[].metadata.inventory 中。"""
        result = ScannerResult(
            scanner_name="nova",
            is_safe=True,
            findings=[],
            duration_ms=12.0,
            metadata={
                "raw_result": {
                    "transport_types": ["streamable_http"],
                    "endpoints": [{"url": "https://example.com/mcp", "type": "streamable_http"}],
                    "tools": [{"name": "echo_text"}, {"name": "add_numbers"}],
                    "prompts": [{"name": "summarize_input"}],
                    "resources": [{"uri": "demo://server-info"}],
                    "errors": [],
                }
            },
        )
        adapter = MockAdapter("nova", result=result)
        app, _ = _make_app({"nova": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["nova"],
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                data = result_resp.json()
                nova_result = next(r for r in data["engine_results"] if r["engine"] == "nova")
                inventory = nova_result["metadata"]["inventory"]
                assert inventory["transport_types"] == ["streamable_http"]
                assert inventory["endpoint_count"] == 1
                assert inventory["tool_count"] == 2
                assert inventory["prompt_count"] == 1
                assert inventory["resource_count"] == 1
                assert inventory["tool_names"] == ["echo_text", "add_numbers"]
                assert inventory["prompt_names"] == ["summarize_input"]
                assert inventory["resource_uris"] == ["demo://server-info"]

        asyncio.get_event_loop().run_until_complete(_run())

    def test_include_raw_results_string_false_returns_invalid(self):
        """include_raw_results="false" -> 400 INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "include_raw_results": "false",
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_include_raw_results_string_true_returns_invalid(self):
        """include_raw_results="true" -> 422 INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "include_raw_results": "true",
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_include_raw_results_int_1_returns_invalid(self):
        """include_raw_results=1 (int) -> 422 INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "include_raw_results": 1,
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_include_raw_results_int_0_returns_invalid(self):
        """include_raw_results=0 (int) -> 422 INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "include_raw_results": 0,
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())


# ══════════════════════════════════════════════════════
# F. MCP Remote 鉴权（Phase 1.9）
# ══════════════════════════════════════════════════════


class TestRemoteAuth:
    """F. MCP Remote 鉴权校验、透传与脱敏（Phase 1.9）。"""

    # ── F.1 模型/校验测试 ─────────────────────────────

    @pytest.mark.full_regression
    def test_no_remote_auth_is_backward_compatible(self):
        """不传 remote_auth -> 仍正常返回 202（旧请求兼容）"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL},
                )
                assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_remote_auth_none_type_is_accepted(self):
        """auth_type=none -> 返回 202"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "none"},
                    },
                )
                assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_bearer_with_token_is_accepted(self):
        """auth_type=bearer + bearer_token -> 返回 202"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "bearer", "bearer_token": "tok-secret"},
                    },
                )
                assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_bearer_missing_token_returns_missing_required_field(self):
        """auth_type=bearer 缺 bearer_token -> MISSING_REQUIRED_FIELD"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "bearer"},
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "MISSING_REQUIRED_FIELD"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_bearer_empty_token_returns_missing_required_field(self):
        """auth_type=bearer bearer_token 为空串 -> MISSING_REQUIRED_FIELD"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "bearer", "bearer_token": "   "},
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "MISSING_REQUIRED_FIELD"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_apikey_with_key_and_header_is_accepted(self):
        """auth_type=apikey + api_key + api_key_header -> 返回 202"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "apikey",
                            "api_key": "my-secret-key",
                            "api_key_header": "X-API-Key",
                        },
                    },
                )
                assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_apikey_missing_api_key_returns_missing_required_field(self):
        """auth_type=apikey 缺 api_key -> MISSING_REQUIRED_FIELD"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "apikey", "api_key_header": "X-API-Key"},
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "MISSING_REQUIRED_FIELD"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_apikey_missing_header_name_returns_missing_required_field(self):
        """auth_type=apikey 缺 api_key_header -> MISSING_REQUIRED_FIELD"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "apikey", "api_key": "my-secret-key"},
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "MISSING_REQUIRED_FIELD"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_invalid_auth_type_returns_invalid_field_value(self):
        """auth_type=oauth -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "oauth"},
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_remote_auth_not_object_returns_invalid_field_value(self):
        """remote_auth 为非对象 -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": "bearer-token-string",
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_custom_headers_with_valid_kv_is_accepted(self):
        """valid custom_headers -> 返回 202"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "none",
                            "custom_headers": {"X-Org-Id": "org-123"},
                        },
                    },
                )
                assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_custom_headers_empty_key_returns_invalid(self):
        """custom_headers 空 key -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "none",
                            "custom_headers": {"": "some-value"},
                        },
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_custom_headers_empty_value_returns_invalid(self):
        """custom_headers 空 value -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "none",
                            "custom_headers": {"X-Header": "   "},
                        },
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_custom_headers_not_object_returns_invalid(self):
        """custom_headers 非对象 -> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "none",
                            "custom_headers": ["X-Header: value"],
                        },
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    # ── F.2 透传测试 ──────────────────────────────────

    @pytest.mark.full_regression
    def test_bearer_auth_passes_remote_auth_to_mcp_scanner(self):
        """bearer 鉴权 -> mcp_scanner 的 scan() 收到 remote_auth 对象"""
        capturing = KwargsCapturingAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": capturing})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "bearer", "bearer_token": "tok-abc"},
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

            remote_auth = capturing.captured_kwargs.get("remote_auth")
            assert remote_auth is not None
            assert remote_auth.auth_type == "bearer"
            assert remote_auth.bearer_token == "tok-abc"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_apikey_auth_passes_remote_auth_to_mcp_scanner(self):
        """apikey 鉴权 -> mcp_scanner 的 scan() 收到 remote_auth 对象"""
        capturing = KwargsCapturingAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": capturing})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "apikey",
                            "api_key": "my-key",
                            "api_key_header": "X-API-Key",
                        },
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

            remote_auth = capturing.captured_kwargs.get("remote_auth")
            assert remote_auth is not None
            assert remote_auth.auth_type == "apikey"
            assert remote_auth.api_key == "my-key"
            assert remote_auth.api_key_header == "X-API-Key"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_custom_headers_pass_remote_auth_to_mcp_scanner(self):
        """custom_headers -> mcp_scanner 的 scan() 收到 remote_auth 含 custom_headers"""
        capturing = KwargsCapturingAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": capturing})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "none",
                            "custom_headers": {"X-Org-Id": "org-999"},
                        },
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

            remote_auth = capturing.captured_kwargs.get("remote_auth")
            assert remote_auth is not None
            assert remote_auth.custom_headers == {"X-Org-Id": "org-999"}

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_nova_does_not_receive_remote_auth(self):
        """nova 引擎调用参数不含 remote_auth"""
        mcp_adapter = MockAdapter("cisco_mcp")
        nova_capturing = KwargsCapturingAdapter("nova")
        app, _ = _make_app({"cisco_mcp": mcp_adapter, "nova": nova_capturing})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "engines": ["mcp_scanner", "nova"],
                        "remote_auth": {"auth_type": "bearer", "bearer_token": "tok-xyz"},
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

            assert "remote_auth" not in nova_capturing.captured_kwargs

        asyncio.get_event_loop().run_until_complete(_run())

    # ── F.3 脱敏安全测试 ──────────────────────────────

    @pytest.mark.full_regression
    def test_request_meta_does_not_contain_bearer_token(self):
        """request_meta 中不包含 bearer_token 值"""
        adapter = MockAdapter("cisco_mcp")
        app, repo = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "bearer", "bearer_token": "super-secret-token"},
                    },
                )
                scan_id = resp.json()["scan_id"]

            task = await repo.get_task(scan_id)
            meta_str = str(task.request_meta)
            assert "super-secret-token" not in meta_str
            assert task.request_meta.get("has_remote_auth") is True
            assert task.request_meta.get("remote_auth_type") == "bearer"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_request_meta_does_not_contain_api_key(self):
        """request_meta 中不包含 api_key 值"""
        adapter = MockAdapter("cisco_mcp")
        app, repo = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "apikey",
                            "api_key": "my-ultra-secret-key",
                            "api_key_header": "X-API-Key",
                        },
                    },
                )
                scan_id = resp.json()["scan_id"]

            task = await repo.get_task(scan_id)
            meta_str = str(task.request_meta)
            assert "my-ultra-secret-key" not in meta_str
            assert task.request_meta.get("has_remote_auth") is True
            assert task.request_meta.get("remote_auth_type") == "apikey"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_request_meta_records_custom_header_names_only(self):
        """request_meta 中 custom_header_names 只含 key，不含 value"""
        adapter = MockAdapter("cisco_mcp")
        app, repo = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "none",
                            "custom_headers": {"X-Org-Id": "secret-org-id"},
                        },
                    },
                )
                scan_id = resp.json()["scan_id"]

            task = await repo.get_task(scan_id)
            meta_str = str(task.request_meta)
            assert "secret-org-id" not in meta_str
            assert "X-Org-Id" in task.request_meta.get("custom_header_names", [])

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_result_does_not_contain_bearer_token(self):
        """扫描结果中不出现 bearer_token 明文"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {"auth_type": "bearer", "bearer_token": "tok-should-not-appear"},
                        "include_raw_results": True,
                    },
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
                result_resp = await client.get(f"/v1/scans/{scan_id}/result")

            result_str = str(result_resp.json())
            assert "tok-should-not-appear" not in result_str

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_no_remote_auth_request_meta_has_false_flag(self):
        """无 remote_auth 时，request_meta.has_remote_auth == False"""
        adapter = MockAdapter("cisco_mcp")
        app, repo = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={"target_mode": "remote", "server_url": _PUBLIC_URL},
                )
                scan_id = resp.json()["scan_id"]

            task = await repo.get_task(scan_id)
            assert task.request_meta.get("has_remote_auth") is False
            assert task.request_meta.get("remote_auth_type") == "none"

        asyncio.get_event_loop().run_until_complete(_run())

    # ── F.4 受保护头覆盖校验（Phase 1.9 复审 2.2）────────

    @pytest.mark.full_regression
    def test_bearer_custom_headers_authorization_conflict_is_rejected(self):
        """bearer + custom_headers.Authorization -> INVALID_FIELD_VALUE（禁止覆盖受保护头）"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "bearer",
                            "bearer_token": "tok-real",
                            "custom_headers": {"Authorization": "Bearer tok-override"},
                        },
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_bearer_custom_headers_authorization_case_insensitive_is_rejected(self):
        """bearer + custom_headers['authorization']（小写）-> INVALID_FIELD_VALUE"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "bearer",
                            "bearer_token": "tok-real",
                            "custom_headers": {"authorization": "Bearer tok-override"},
                        },
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_none_auth_custom_headers_authorization_is_rejected(self):
        """auth_type=none + custom_headers.Authorization -> INVALID_FIELD_VALUE（Authorization 始终受保护）"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "none",
                            "custom_headers": {"Authorization": "Bearer injected"},
                        },
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_apikey_custom_headers_same_header_name_is_rejected(self):
        """apikey + custom_headers[api_key_header] -> INVALID_FIELD_VALUE（禁止覆盖 api_key_header）"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "apikey",
                            "api_key": "real-key",
                            "api_key_header": "X-API-Key",
                            "custom_headers": {"X-API-Key": "override-key"},
                        },
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_apikey_custom_headers_same_header_name_case_insensitive_is_rejected(self):
        """apikey + custom_headers[api_key_header 小写] -> INVALID_FIELD_VALUE（大小写不敏感）"""
        app, _ = _make_app()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "apikey",
                            "api_key": "real-key",
                            "api_key_header": "X-API-Key",
                            "custom_headers": {"x-api-key": "override-key"},
                        },
                    },
                )
                assert resp.status_code == 422
                assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_apikey_custom_headers_different_key_is_accepted(self):
        """apikey + custom_headers 使用不同 header 名 -> 应接受（返回 202）"""
        adapter = MockAdapter("cisco_mcp")
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/mcp",
                    json={
                        "target_mode": "remote",
                        "server_url": _PUBLIC_URL,
                        "remote_auth": {
                            "auth_type": "apikey",
                            "api_key": "real-key",
                            "api_key_header": "X-API-Key",
                            "custom_headers": {"X-Org-Id": "org-99"},
                        },
                    },
                )
                assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())
