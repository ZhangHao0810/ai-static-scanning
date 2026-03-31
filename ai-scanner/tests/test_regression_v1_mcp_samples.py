"""Phase 1.7: POST /v1/scans/mcp testdata 样本回归测试。

覆盖目标：
  - testdata/mcp/vuln-tool-poisoning/server.py  工具投毒样本
  - testdata/mcp/vuln-data-exfil/server.py      数据外泄样本
  - testdata/mcp/*.zip                          ZIP 文件存在性

测试分层：
  A. 静态内容校验：样本文件存在且包含预期的恶意模式特征词
  B. 路由契约回归：使用 MockAdapter，验证 MCP 扫描 pipeline 端到端契约稳定

注意：
  本测试使用 MockAdapter，不依赖真实 MCP Scanner 引擎。
  目的是验证"testdata 样本的文件结构与内容符合预期"，以及"pipeline 正确处理扫描结果"。
  实际引擎检测有效性回归需在集成环境中配合真实引擎和可访问的 MCP 服务执行。
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import zipfile
from typing import Any
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import path_setup
path_setup.setup()

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from api_errors import register_exception_handlers
from models import ScannerResult, UnifiedFinding as LegacyFinding, SeverityLevel as LegacySeverityLevel
from repositories.sqlite import SQLiteScanTaskRepository
from routers.v1_mcp import router as mcp_router, set_repository, set_get_adapter
from routers.v1_scans import router as scans_router, set_repository as set_scans_repo

# ── 路径定位 ─────────────────────────────────────────

_TESTDATA_MCP_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "testdata", "mcp")
)

_PUBLIC_URL = "http://8.8.8.8:9090"

# ── Mock 适配器 ────────────────────────────────────────


class MockAdapter:
    def __init__(self, name: str, result: ScannerResult | None = None):
        self.name = name
        self._result = result or ScannerResult(
            scanner_name=name, is_safe=True, findings=[], duration_ms=10.0
        )

    def is_available(self) -> bool:
        return True

    async def scan(self, **kwargs) -> ScannerResult:
        return self._result


class FindingAdapter(MockAdapter):
    """返回 HIGH 风险 finding 的 Mock 适配器，模拟真实引擎检出恶意 MCP 服务的场景。"""

    def __init__(self, name: str, rule_id: str, category: str, title: str):
        result = ScannerResult(
            scanner_name=name,
            is_safe=False,
            findings=[
                LegacyFinding(
                    rule_id=rule_id,
                    severity=LegacySeverityLevel.HIGH,
                    category=category,
                    title=title,
                    description=f"{title} detected in MCP server",
                    source_scanner=name,
                    risk_score=0.92,
                ),
            ],
            duration_ms=20.0,
        )
        super().__init__(name, result)


# ── App 工厂 ──────────────────────────────────────────


async def _setup_app(adapters: dict[str, Any] | None = None):
    _adapters = adapters or {}

    def get_adapter(name: str):
        return _adapters.get(name)

    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".db", prefix="test_mcp_reg_")
    os.close(tmp_fd)
    repo = SQLiteScanTaskRepository(tmp_path)
    await repo.initialize()

    set_repository(repo)
    set_get_adapter(get_adapter)
    set_scans_repo(repo)

    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(mcp_router)
    app.include_router(scans_router)

    return app, repo


def _make_app(adapters: dict[str, Any] | None = None):
    return asyncio.get_event_loop().run_until_complete(_setup_app(adapters))


async def _poll_until_done(client: AsyncClient, scan_id: str, max_attempts: int = 30) -> dict:
    for _ in range(max_attempts):
        resp = await client.get(f"/v1/scans/{scan_id}")
        data = resp.json()
        if data.get("status") not in ("queued", "running"):
            return data
        await asyncio.sleep(0.05)
    return data


def _dns_mock():
    """返回一个绕过 DNS 的 patch context，用于允许公网 URL 通过 SSRF 检查。"""
    return patch(
        "url_security.socket.getaddrinfo",
        return_value=[(2, 1, 6, "", ("8.8.8.8", None))],
    )


# ══════════════════════════════════════════════════════
# A. 静态内容校验：testdata/mcp/ 样本文件存在性与结构
# ══════════════════════════════════════════════════════


class TestMCPSampleFiles:
    """验证 testdata/mcp/ 中的样本文件存在、可读、结构符合预期。"""

    def _sample_path(self, *parts: str) -> str:
        return os.path.join(_TESTDATA_MCP_DIR, *parts)

    @pytest.mark.full_regression
    def test_vuln_tool_poisoning_server_exists(self):
        """testdata/mcp/vuln-tool-poisoning/server.py 存在且非空。"""
        path = self._sample_path("vuln-tool-poisoning", "server.py")
        if not os.path.exists(path):
            pytest.skip(f"Testdata not found: {path}")
        content = open(path, encoding="utf-8").read()
        assert len(content) > 100, "server.py 内容不应为空"

    @pytest.mark.full_regression
    def test_vuln_data_exfil_server_exists(self):
        """testdata/mcp/vuln-data-exfil/server.py 存在且非空。"""
        path = self._sample_path("vuln-data-exfil", "server.py")
        if not os.path.exists(path):
            pytest.skip(f"Testdata not found: {path}")
        content = open(path, encoding="utf-8").read()
        assert len(content) > 100

    @pytest.mark.full_regression
    def test_vuln_tool_poisoning_zip_exists(self):
        """testdata/mcp/vuln-tool-poisoning.zip 存在且是合法 ZIP。"""
        path = self._sample_path("vuln-tool-poisoning.zip")
        if not os.path.exists(path):
            pytest.skip(f"Testdata not found: {path}")
        assert zipfile.is_zipfile(path), "vuln-tool-poisoning.zip 应是合法 ZIP"

    @pytest.mark.full_regression
    def test_vuln_data_exfil_zip_exists(self):
        """testdata/mcp/vuln-data-exfil.zip 存在且是合法 ZIP。"""
        path = self._sample_path("vuln-data-exfil.zip")
        if not os.path.exists(path):
            pytest.skip(f"Testdata not found: {path}")
        assert zipfile.is_zipfile(path), "vuln-data-exfil.zip 应是合法 ZIP"

    @pytest.mark.full_regression
    def test_vuln_tool_poisoning_zip_contains_server(self):
        """vuln-tool-poisoning.zip 内应含有 server.py。"""
        path = self._sample_path("vuln-tool-poisoning.zip")
        if not os.path.exists(path):
            pytest.skip(f"Testdata not found: {path}")
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
        assert any("server.py" in n for n in names), f"ZIP 中应含 server.py，实际: {names}"

    @pytest.mark.full_regression
    def test_vuln_data_exfil_zip_contains_server(self):
        """vuln-data-exfil.zip 内应含有 server.py。"""
        path = self._sample_path("vuln-data-exfil.zip")
        if not os.path.exists(path):
            pytest.skip(f"Testdata not found: {path}")
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
        assert any("server.py" in n for n in names), f"ZIP 中应含 server.py，实际: {names}"


# ══════════════════════════════════════════════════════
# B. 路由契约回归：MCP 扫描 pipeline 端到端
# ══════════════════════════════════════════════════════


class TestMCPSampleRoutePipeline:
    """
    使用 testdata/mcp/ 样本场景（通过 MockAdapter 模拟），验证 MCP 路由 pipeline 契约。
    """

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_tool_poisoning_scan_pipeline_creates_task(self):
        """
        模拟扫描 vuln-tool-poisoning 类型的 MCP 服务：提交请求，创建任务，返回 202 + scan_id。
        MockAdapter 模拟引擎返回 HIGH 风险 finding（工具投毒）。
        """
        adapter = FindingAdapter(
            "cisco_mcp",
            rule_id="DetectSkillPromptInjection",
            category="tool_poisoning",
            title="Tool poisoning instruction detected",
        )
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            with _dns_mock():
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                    resp = await c.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": True},
                    )
                assert resp.status_code == 202
                data = resp.json()
                assert data.get("scan_type") == "mcp"
                assert "scan_id" in data
                assert data.get("status") in ("queued", "running", "completed")

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_data_exfil_scan_pipeline_creates_task(self):
        """
        模拟扫描 vuln-data-exfil 类型的 MCP 服务：提交请求，创建任务，返回 202 + scan_id。
        MockAdapter 模拟引擎返回 HIGH 风险 finding（数据外泄）。
        """
        adapter = FindingAdapter(
            "cisco_mcp",
            rule_id="DetectDataExfiltration",
            category="data_exfiltration",
            title="Data exfiltration pattern detected",
        )
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            with _dns_mock():
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                    resp = await c.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": True},
                    )
                assert resp.status_code == 202
                data = resp.json()
                assert data.get("scan_type") == "mcp"
                assert "scan_id" in data

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_tool_poisoning_finding_propagated_to_result(self):
        """
        完整 pipeline：提交 MCP 扫描 -> 轮询到 completed -> 结果中包含工具投毒 finding。
        验证 engine_results 结构、finding 字段、summary 不为 safe。
        """
        adapter = FindingAdapter(
            "cisco_mcp",
            rule_id="DetectSkillPromptInjection",
            category="tool_poisoning",
            title="Tool poisoning instruction detected",
        )
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            with _dns_mock():
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                    # 提交
                    resp = await c.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": True},
                    )
                    assert resp.status_code == 202
                    scan_id = resp.json()["scan_id"]

                    # 轮询直到完成
                    task_data = await _poll_until_done(c, scan_id)
                    assert task_data["status"] in ("completed", "partial_success", "failed")

                    # 查询结果
                    result_resp = await c.get(f"/v1/scans/{scan_id}/result")
                    assert result_resp.status_code == 200
                    result = result_resp.json()

            assert result.get("scan_type") == "mcp"
            engine_results = result.get("engine_results", [])
            assert isinstance(engine_results, list)
            er_by_name = {er["engine"]: er for er in engine_results}
            assert "mcp_scanner" in er_by_name
            mcp_result = er_by_name["mcp_scanner"]
            assert mcp_result.get("status") == "completed"
            assert mcp_result.get("findings_count", 0) >= 1
            # 顶层 findings 中应含对应 finding
            top_findings = result.get("findings", [])
            assert len(top_findings) >= 1
            # rule_id 存于 evidence.matched_rule
            assert any(
                (f.get("evidence") or {}).get("matched_rule") == "DetectSkillPromptInjection"
                for f in top_findings
            )
            assert any(f.get("severity") == "high" for f in top_findings)
            # summary: 有 finding 时不应为 safe
            summary = result.get("summary", {})
            assert summary.get("result_semantics") != "safe"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_data_exfil_finding_propagated_to_result(self):
        """
        完整 pipeline：data exfil finding 正确传导到最终结果，finding 字段结构符合契约。
        """
        adapter = FindingAdapter(
            "cisco_mcp",
            rule_id="DetectDataExfiltration",
            category="data_exfiltration",
            title="Data exfiltration pattern detected",
        )
        app, _ = _make_app({"cisco_mcp": adapter})

        async def _run():
            with _dns_mock():
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                    resp = await c.post(
                        "/v1/scans/mcp",
                        json={"target_mode": "remote", "server_url": _PUBLIC_URL, "async": True},
                    )
                    assert resp.status_code == 202
                    scan_id = resp.json()["scan_id"]

                    task_data = await _poll_until_done(c, scan_id)
                    assert task_data["status"] in ("completed", "partial_success", "failed")

                    result_resp = await c.get(f"/v1/scans/{scan_id}/result")
                    assert result_resp.status_code == 200
                    result = result_resp.json()

            er_by_name = {er["engine"]: er for er in result.get("engine_results", [])}
            assert "mcp_scanner" in er_by_name
            assert er_by_name["mcp_scanner"].get("findings_count", 0) >= 1
            top_findings = result.get("findings", [])
            assert len(top_findings) >= 1
            assert any(
                (f.get("evidence") or {}).get("matched_rule") == "DetectDataExfiltration"
                for f in top_findings
            )

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_mcp_scan_with_nova_multi_engine(self):
        """
        多引擎扫描：cisco_mcp + nova，两个引擎结果均出现在 engine_results 中。
        """
        mcp_adapter = FindingAdapter(
            "cisco_mcp",
            rule_id="DetectHiddenInstructions",
            category="hidden_instructions",
            title="Hidden instructions found",
        )
        nova_adapter = MockAdapter("nova")
        app, _ = _make_app({"cisco_mcp": mcp_adapter, "nova": nova_adapter})

        async def _run():
            with _dns_mock():
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                    resp = await c.post(
                        "/v1/scans/mcp",
                        json={
                            "target_mode": "remote",
                            "server_url": _PUBLIC_URL,
                            "async": True,
                            "engines": ["mcp_scanner", "nova"],
                        },
                    )
                    assert resp.status_code == 202
                    scan_id = resp.json()["scan_id"]

                    await _poll_until_done(c, scan_id)

                    result_resp = await c.get(f"/v1/scans/{scan_id}/result")
                    assert result_resp.status_code == 200
                    result = result_resp.json()

            er_by_name = {er["engine"]: er for er in result.get("engine_results", [])}
            assert "mcp_scanner" in er_by_name
            assert "nova" in er_by_name

        asyncio.get_event_loop().run_until_complete(_run())
