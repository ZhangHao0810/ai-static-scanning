"""cisco_mcp_scanner 适配器契约测试（Phase 1.9 复审修复）。

验证 adapter._scan_remote() 向底层 mcp-scanner SDK 传递的参数名为 http_headers，
不依赖真实 mcpscanner 包，使用 stub Scanner 覆盖签名契约。
"""

from __future__ import annotations

import asyncio
import sys
import os
from enum import Enum
from typing import Any
from unittest.mock import MagicMock, AsyncMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import path_setup
path_setup.setup()


# ── Stub scanner ──────────────────────────────────────


class _StubScanResult:
    """mcpscanner 扫描结果 stub，仅包含 is_safe 与 findings。"""
    is_safe = True
    findings = []


class _StubScanner:
    """mcpscanner.Scanner stub，记录每次调用的关键字参数。"""

    def __init__(self, config=None):
        self.tools_kwargs: dict[str, Any] = {}
        self.prompts_kwargs: dict[str, Any] = {}
        self.resources_kwargs: dict[str, Any] = {}

    async def scan_remote_server_tools(self, server_url, **kwargs):
        self.tools_kwargs = kwargs
        return [_StubScanResult()]

    async def scan_remote_server_prompts(self, server_url, **kwargs):
        self.prompts_kwargs = kwargs
        return [_StubScanResult()]

    async def scan_remote_server_resources(self, server_url, **kwargs):
        self.resources_kwargs = kwargs
        return [_StubScanResult()]


class _StubAnalyzerEnum(str, Enum):
    YARA = "yara"
    LLM = "llm"
    BEHAVIORAL = "behavioral"


def _make_stub_modules(stub_scanner: _StubScanner):
    """构造 mcpscanner stub 模块，注入到 sys.modules。"""
    mcpscanner_mod = MagicMock()
    mcpscanner_mod.Scanner = MagicMock(return_value=stub_scanner)
    mcpscanner_mod.Config = MagicMock(return_value=MagicMock())

    core_models_mod = MagicMock()
    core_models_mod.AnalyzerEnum = _StubAnalyzerEnum

    return mcpscanner_mod, core_models_mod


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ══════════════════════════════════════════════════════
# G. Adapter → SDK 参数契约（Phase 1.9 复审 2.1）
# ══════════════════════════════════════════════════════


class TestCiscoMCPAdapterHttpHeadersContract:
    """G. 验证 adapter 向底层 SDK 传递 http_headers（不是 headers）。"""

    def _make_adapter_with_stub(self):
        """返回 (adapter_instance, stub_scanner)。"""
        from adapters.cisco_mcp_scanner import CiscoMCPScannerAdapter

        stub = _StubScanner()
        mcpscanner_mod, core_models_mod = _make_stub_modules(stub)

        with patch.dict(
            "sys.modules",
            {
                "mcpscanner": mcpscanner_mod,
                "mcpscanner.core": MagicMock(),
                "mcpscanner.core.models": core_models_mod,
            },
        ):
            adapter = CiscoMCPScannerAdapter.__new__(CiscoMCPScannerAdapter)
            adapter._available = True

        return adapter, stub, mcpscanner_mod, core_models_mod

    @pytest.mark.full_regression
    def test_bearer_auth_passes_http_headers_to_scan_tools(self):
        """bearer 鉴权 -> scan_remote_server_tools 收到 http_headers，不是 headers"""
        from models_v1 import MCPRemoteAuthRequest

        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()
        remote_auth = MCPRemoteAuthRequest(auth_type="bearer", bearer_token="tok-123")

        async def _run_inner():
            with patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(
                    server_url="http://8.8.8.8:9090",
                    remote_auth=remote_auth,
                )

        _run(_run_inner())

        assert "http_headers" in stub.tools_kwargs, (
            "scan_remote_server_tools 应收到 http_headers 参数"
        )
        assert stub.tools_kwargs["http_headers"].get("Authorization") == "Bearer tok-123"
        assert "headers" not in stub.tools_kwargs, (
            "不应传递 headers（错误参数名）"
        )

    @pytest.mark.full_regression
    def test_bearer_auth_passes_http_headers_to_scan_prompts(self):
        """bearer 鉴权 -> scan_remote_server_prompts 收到 http_headers"""
        from models_v1 import MCPRemoteAuthRequest

        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()
        remote_auth = MCPRemoteAuthRequest(auth_type="bearer", bearer_token="tok-456")

        async def _run_inner():
            with patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(
                    server_url="http://8.8.8.8:9090",
                    remote_auth=remote_auth,
                )

        _run(_run_inner())

        assert "http_headers" in stub.prompts_kwargs
        assert stub.prompts_kwargs["http_headers"].get("Authorization") == "Bearer tok-456"
        assert "headers" not in stub.prompts_kwargs

    @pytest.mark.full_regression
    def test_bearer_auth_passes_http_headers_to_scan_resources(self):
        """bearer 鉴权 -> scan_remote_server_resources 收到 http_headers"""
        from models_v1 import MCPRemoteAuthRequest

        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()
        remote_auth = MCPRemoteAuthRequest(auth_type="bearer", bearer_token="tok-789")

        async def _run_inner():
            with patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(
                    server_url="http://8.8.8.8:9090",
                    remote_auth=remote_auth,
                )

        _run(_run_inner())

        assert "http_headers" in stub.resources_kwargs
        assert stub.resources_kwargs["http_headers"].get("Authorization") == "Bearer tok-789"
        assert "headers" not in stub.resources_kwargs

    @pytest.mark.full_regression
    def test_apikey_auth_passes_http_headers_to_all_scan_methods(self):
        """apikey 鉴权 -> 三个 scan_remote_server_* 方法均收到 http_headers"""
        from models_v1 import MCPRemoteAuthRequest

        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()
        remote_auth = MCPRemoteAuthRequest(
            auth_type="apikey",
            api_key="my-key",
            api_key_header="X-API-Key",
        )

        async def _run_inner():
            with patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(
                    server_url="http://8.8.8.8:9090",
                    remote_auth=remote_auth,
                )

        _run(_run_inner())

        for method_name, kwargs in [
            ("tools", stub.tools_kwargs),
            ("prompts", stub.prompts_kwargs),
            ("resources", stub.resources_kwargs),
        ]:
            assert "http_headers" in kwargs, f"scan_remote_server_{method_name} 应收到 http_headers"
            assert kwargs["http_headers"].get("X-API-Key") == "my-key", (
                f"scan_remote_server_{method_name} http_headers 应含 X-API-Key"
            )
            assert "headers" not in kwargs, f"scan_remote_server_{method_name} 不应传 headers"

    @pytest.mark.full_regression
    def test_custom_headers_passes_via_http_headers(self):
        """custom_headers -> 以 http_headers 传给底层 SDK"""
        from models_v1 import MCPRemoteAuthRequest

        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()
        remote_auth = MCPRemoteAuthRequest(
            auth_type="none",
            custom_headers={"X-Org-Id": "org-42"},
        )

        async def _run_inner():
            with patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(
                    server_url="http://8.8.8.8:9090",
                    remote_auth=remote_auth,
                )

        _run(_run_inner())

        assert stub.tools_kwargs.get("http_headers", {}).get("X-Org-Id") == "org-42"
        assert "headers" not in stub.tools_kwargs

    @pytest.mark.full_regression
    def test_no_auth_does_not_pass_http_headers(self):
        """无鉴权 -> scan_remote_server_* 不传 http_headers（保持简洁调用）"""
        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()

        async def _run_inner():
            with patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(
                    server_url="http://8.8.8.8:9090",
                    remote_auth=None,
                )

        _run(_run_inner())

        assert "http_headers" not in stub.tools_kwargs
        assert "headers" not in stub.tools_kwargs

    @pytest.mark.full_regression
    def test_build_auth_headers_bearer(self):
        """_build_auth_headers: bearer -> Authorization: Bearer <token>"""
        from adapters.cisco_mcp_scanner import CiscoMCPScannerAdapter
        from models_v1 import MCPRemoteAuthRequest

        adapter = CiscoMCPScannerAdapter.__new__(CiscoMCPScannerAdapter)
        remote_auth = MCPRemoteAuthRequest(auth_type="bearer", bearer_token="mytoken")
        headers = adapter._build_auth_headers(remote_auth)
        assert headers == {"Authorization": "Bearer mytoken"}

    @pytest.mark.full_regression
    def test_build_auth_headers_apikey(self):
        """_build_auth_headers: apikey -> {api_key_header: api_key}"""
        from adapters.cisco_mcp_scanner import CiscoMCPScannerAdapter
        from models_v1 import MCPRemoteAuthRequest

        adapter = CiscoMCPScannerAdapter.__new__(CiscoMCPScannerAdapter)
        remote_auth = MCPRemoteAuthRequest(
            auth_type="apikey", api_key="k", api_key_header="X-Key"
        )
        headers = adapter._build_auth_headers(remote_auth)
        assert headers == {"X-Key": "k"}

    @pytest.mark.full_regression
    def test_build_auth_headers_custom_merged(self):
        """_build_auth_headers: custom_headers 合并到 bearer 头"""
        from adapters.cisco_mcp_scanner import CiscoMCPScannerAdapter
        from models_v1 import MCPRemoteAuthRequest

        adapter = CiscoMCPScannerAdapter.__new__(CiscoMCPScannerAdapter)
        remote_auth = MCPRemoteAuthRequest(
            auth_type="bearer",
            bearer_token="tok",
            custom_headers={"X-Org-Id": "org-1"},
        )
        headers = adapter._build_auth_headers(remote_auth)
        assert headers["Authorization"] == "Bearer tok"
        assert headers["X-Org-Id"] == "org-1"

    @pytest.mark.full_regression
    def test_default_analyzers_enable_llm_when_llm_configured(self):
        """已配置 LLM 时，默认分析器应为 YARA + LLM。"""
        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()

        async def _run_inner():
            with patch("adapters.cisco_mcp_scanner.config.LLM_API_KEY", "test-llm-key"), patch(
                "adapters.cisco_mcp_scanner.config.LLM_MODEL", "anthropic/claude-test"
            ), patch(
                "adapters.cisco_mcp_scanner.config.LLM_BASE_URL", "https://llm.gateway"
            ), patch(
                "adapters.cisco_mcp_scanner.config.LLM_API_VERSION", "2025-01-01"
            ), patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(server_url="http://8.8.8.8:9090")

        _run(_run_inner())

        assert stub.tools_kwargs["analyzers"] == [
            _StubAnalyzerEnum.YARA,
            _StubAnalyzerEnum.LLM,
        ]
        assert mcpscanner_mod.Config.call_args.kwargs["llm_provider_api_key"] == "test-llm-key"
        assert mcpscanner_mod.Config.call_args.kwargs["llm_model"] == "anthropic/claude-test"
        assert mcpscanner_mod.Config.call_args.kwargs["llm_base_url"] == "https://llm.gateway"
        assert mcpscanner_mod.Config.call_args.kwargs["llm_api_version"] == "2025-01-01"

    @pytest.mark.full_regression
    def test_openai_compatible_model_name_is_normalized_for_litellm(self):
        """OpenAI 兼容网关 + 裸模型名时，应补成 openai/<model>。"""
        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()

        async def _run_inner():
            with patch("adapters.cisco_mcp_scanner.config.LLM_API_KEY", "test-llm-key"), patch(
                "adapters.cisco_mcp_scanner.config.LLM_MODEL", "glm-4-flashx-250414"
            ), patch(
                "adapters.cisco_mcp_scanner.config.LLM_BASE_URL",
                "https://open.bigmodel.cn/api/paas/v4/",
            ), patch(
                "adapters.cisco_mcp_scanner.config.LLM_EVALUATOR", "openai"
            ), patch(
                "adapters.cisco_mcp_scanner.config.LLM_API_VERSION", ""
            ), patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(server_url="http://8.8.8.8:9090")

        _run(_run_inner())

        assert mcpscanner_mod.Config.call_args.kwargs["llm_model"] == (
            "openai/glm-4-flashx-250414"
        )

    @pytest.mark.full_regression
    def test_explicit_analyzers_use_lowercase_values(self):
        """显式 analyzers=['llm','behavioral'] 应正确映射到底层枚举。"""
        adapter, stub, mcpscanner_mod, core_models_mod = self._make_adapter_with_stub()

        async def _run_inner():
            with patch.dict(
                "sys.modules",
                {
                    "mcpscanner": mcpscanner_mod,
                    "mcpscanner.core": MagicMock(),
                    "mcpscanner.core.models": core_models_mod,
                },
            ):
                return await adapter._scan_remote(
                    server_url="http://8.8.8.8:9090",
                    analyzers=["llm", "behavioral"],
                )

        _run(_run_inner())

        assert stub.tools_kwargs["analyzers"] == [
            _StubAnalyzerEnum.LLM,
            _StubAnalyzerEnum.BEHAVIORAL,
        ]
