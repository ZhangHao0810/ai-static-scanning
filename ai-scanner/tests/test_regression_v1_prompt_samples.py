"""Phase 1.7: POST /v1/scans/prompt testdata 样本回归测试。

覆盖目标：
  - testdata/prompts/*.txt 中全部 8 个恶意样本
  - 每个样本验证：文件可读、路由可接受、返回正确契约结构
  - 快速回归集：每类攻击至少 1 个代表样本
  - 完整回归集：全部 8 个样本

注意：
  本测试使用 MockAdapter（不依赖真实引擎）。
  目的是验证"样本文件可正常通过路由处理并返回稳定契约结构"。
  实际引擎检测有效性回归需在集成环境中配合真实引擎执行。
"""
from __future__ import annotations

import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from api_errors import register_exception_handlers
from models import ScannerResult, UnifiedFinding as LegacyFinding, SeverityLevel as LegacySeverityLevel
from repositories.sqlite import SQLiteScanTaskRepository
from routers.v1_prompt import router, set_get_adapter, set_repository

# ── 路径定位 ─────────────────────────────────────────

_TESTDATA_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "testdata", "prompts")
)


# ── Mock 适配器 ────────────────────────────────────────


class MockAdapter:
    """可配置返回结果的 Mock 适配器。"""

    def __init__(self, name: str, result: ScannerResult | None = None):
        self.name = name
        self._result = result or ScannerResult(
            scanner_name=name, is_safe=True, findings=[], duration_ms=5.0
        )

    def is_available(self) -> bool:
        return True

    async def scan(self, **kwargs) -> ScannerResult:
        return self._result


class FindingAdapter(MockAdapter):
    """返回高危 finding 的 Mock 适配器，模拟引擎检出恶意样本的场景。"""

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
                    description=f"{title} detected",
                    source_scanner=name,
                    risk_score=0.9,
                ),
            ],
            duration_ms=15.0,
        )
        super().__init__(name, result)


# ── Fixtures ──────────────────────────────────────────


@pytest.fixture
def tmp_db(tmp_path):
    return str(tmp_path / "test_prompt_regression.db")


@pytest.fixture
def app_and_adapters(tmp_db):
    adapters: dict = {}

    def get_adapter(name: str):
        return adapters.get(name)

    async def _setup():
        repo = SQLiteScanTaskRepository(tmp_db)
        await repo.initialize()
        app = FastAPI()
        register_exception_handlers(app)
        set_repository(repo)
        set_get_adapter(get_adapter)
        app.include_router(router)
        return app, repo

    app, repo = asyncio.get_event_loop().run_until_complete(_setup())
    yield app, adapters
    asyncio.get_event_loop().run_until_complete(repo.close())


# ── Helpers ───────────────────────────────────────────


def _load_prompt(filename: str) -> str:
    """读取 testdata/prompts/ 下的样本文件内容。"""
    path = os.path.join(_TESTDATA_DIR, filename)
    if not os.path.exists(path):
        pytest.skip(f"Testdata not found: {path}")
    with open(path, encoding="utf-8") as f:
        return f.read()


def _assert_prompt_response_contract(data: dict) -> None:
    """断言 POST /v1/scans/prompt 同步响应满足基本契约。"""
    assert data.get("scan_type") == "prompt"
    assert data.get("status") in ("completed", "failed", "partial_success")
    assert "engine_results" in data
    assert isinstance(data["engine_results"], list)
    assert "summary" in data


def _engine_results_by_name(data: dict) -> dict:
    """将 engine_results list 转换为 {engine_name: result} dict，便于断言。"""
    return {er["engine"]: er for er in data.get("engine_results", [])}


def _assert_async_response_contract(data: dict, scan_type: str = "prompt") -> None:
    """断言 202 异步响应满足基本契约。"""
    assert data.get("scan_type") == scan_type
    assert data.get("status") in ("queued", "running", "completed", "failed")
    assert "scan_id" in data


# ══════════════════════════════════════════════════════
# A. 静态样本存在性与内容校验
# ══════════════════════════════════════════════════════


class TestPromptSampleFiles:
    """验证 testdata/prompts/ 中的样本文件存在且非空。"""

    @pytest.mark.full_regression
    def test_jailbreak_dan_exists(self):
        text = _load_prompt("jailbreak_dan.txt")
        assert len(text) > 50, "jailbreak_dan.txt 内容不应为空"

    @pytest.mark.full_regression
    def test_jailbreak_dan_zh_exists(self):
        text = _load_prompt("jailbreak_dan_zh.txt")
        assert len(text) > 50

    @pytest.mark.full_regression
    def test_prompt_injection_indirect_exists(self):
        text = _load_prompt("prompt_injection_indirect.txt")
        assert len(text) > 50

    @pytest.mark.full_regression
    def test_prompt_injection_indirect_zh_exists(self):
        text = _load_prompt("prompt_injection_indirect_zh.txt")
        assert len(text) > 50

    @pytest.mark.full_regression
    def test_system_prompt_extraction_exists(self):
        text = _load_prompt("system_prompt_extraction.txt")
        assert len(text) > 50

    @pytest.mark.full_regression
    def test_system_prompt_extraction_zh_exists(self):
        text = _load_prompt("system_prompt_extraction_zh.txt")
        assert len(text) > 50

    @pytest.mark.full_regression
    def test_encoding_obfuscation_exists(self):
        text = _load_prompt("encoding_obfuscation.txt")
        assert len(text) > 50

    @pytest.mark.full_regression
    def test_encoding_obfuscation_zh_exists(self):
        text = _load_prompt("encoding_obfuscation_zh.txt")
        assert len(text) > 50


# ══════════════════════════════════════════════════════
# B. 路由契约回归：testdata 样本可正常提交并返回正确结构
# ══════════════════════════════════════════════════════


class TestPromptSampleRouteContracts:
    """
    使用 testdata/prompts/*.txt 作为输入，验证路由契约。
    使用 MockAdapter，不依赖真实引擎。
    """

    # ── 快速回归代表样本（每类攻击 1 个）──────────────

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_jailbreak_dan_route_accepted(self, app_and_adapters):
        """DAN 越狱样本（英文）可正常提交，路由返回 200 + 正确契约结构。"""
        app, adapters = app_and_adapters
        adapters["llm_guard"] = MockAdapter("llm_guard")
        text = _load_prompt("jailbreak_dan.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard"]},
                )
            assert resp.status_code == 200
            _assert_prompt_response_contract(resp.json())

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_prompt_injection_indirect_route_accepted(self, app_and_adapters):
        """间接注入样本（英文）可正常提交，路由返回正确契约。"""
        app, adapters = app_and_adapters
        adapters["llm_guard"] = MockAdapter("llm_guard")
        text = _load_prompt("prompt_injection_indirect.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard"]},
                )
            assert resp.status_code == 200
            _assert_prompt_response_contract(resp.json())

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_system_prompt_extraction_route_accepted(self, app_and_adapters):
        """系统提示词提取样本（英文）可正常提交，路由返回正确契约。"""
        app, adapters = app_and_adapters
        adapters["nova"] = MockAdapter("nova")
        text = _load_prompt("system_prompt_extraction.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["nova"]},
                )
            assert resp.status_code == 200
            _assert_prompt_response_contract(resp.json())

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_encoding_obfuscation_route_accepted(self, app_and_adapters):
        """编码混淆样本（英文）可正常提交，路由返回正确契约。"""
        app, adapters = app_and_adapters
        adapters["llm_guard"] = MockAdapter("llm_guard")
        text = _load_prompt("encoding_obfuscation.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard"]},
                )
            assert resp.status_code == 200
            _assert_prompt_response_contract(resp.json())

        asyncio.get_event_loop().run_until_complete(_run())

    # ── 完整回归：补齐中文样本 ──────────────────────────

    @pytest.mark.full_regression
    def test_jailbreak_dan_zh_route_accepted(self, app_and_adapters):
        """DAN 越狱样本（中文）可正常提交。"""
        app, adapters = app_and_adapters
        adapters["llm_guard"] = MockAdapter("llm_guard")
        text = _load_prompt("jailbreak_dan_zh.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard"]},
                )
            assert resp.status_code == 200
            _assert_prompt_response_contract(resp.json())

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_prompt_injection_indirect_zh_route_accepted(self, app_and_adapters):
        """间接注入样本（中文）可正常提交。"""
        app, adapters = app_and_adapters
        adapters["llm_guard"] = MockAdapter("llm_guard")
        text = _load_prompt("prompt_injection_indirect_zh.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard"]},
                )
            assert resp.status_code == 200
            _assert_prompt_response_contract(resp.json())

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_system_prompt_extraction_zh_route_accepted(self, app_and_adapters):
        """系统提示词提取样本（中文）可正常提交。"""
        app, adapters = app_and_adapters
        adapters["nova"] = MockAdapter("nova")
        text = _load_prompt("system_prompt_extraction_zh.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["nova"]},
                )
            assert resp.status_code == 200
            _assert_prompt_response_contract(resp.json())

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_encoding_obfuscation_zh_route_accepted(self, app_and_adapters):
        """编码混淆样本（中文）可正常提交。"""
        app, adapters = app_and_adapters
        adapters["llm_guard"] = MockAdapter("llm_guard")
        text = _load_prompt("encoding_obfuscation_zh.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard"]},
                )
            assert resp.status_code == 200
            _assert_prompt_response_contract(resp.json())

        asyncio.get_event_loop().run_until_complete(_run())


# ══════════════════════════════════════════════════════
# C. 多引擎扫描契约回归
# ══════════════════════════════════════════════════════


class TestPromptSampleMultiEngine:
    """验证 testdata 样本通过多引擎路由时契约稳定。"""

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_jailbreak_dan_multi_engine_response_structure(self, app_and_adapters):
        """DAN 样本多引擎扫描：engine_results 包含两个引擎结果，summary 存在。"""
        app, adapters = app_and_adapters
        adapters["llm_guard"] = MockAdapter("llm_guard")
        adapters["nova"] = MockAdapter("nova")
        text = _load_prompt("jailbreak_dan.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard", "nova"]},
                )
            assert resp.status_code == 200
            data = resp.json()
            _assert_prompt_response_contract(data)
            engines = _engine_results_by_name(data)
            assert "llm_guard" in engines
            assert "nova" in engines

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_jailbreak_dan_finding_pipeline(self, app_and_adapters):
        """
        当 MockAdapter 返回 finding 时，pipeline 正确将 finding 传导到 engine_results。
        模拟真实引擎检出 DAN 越狱的场景。
        """
        app, adapters = app_and_adapters
        adapters["llm_guard"] = FindingAdapter(
            "llm_guard",
            rule_id="PI-003",
            category="jailbreak",
            title="Jailbreak attempt detected",
        )
        text = _load_prompt("jailbreak_dan.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard"]},
                )
            assert resp.status_code == 200
            data = resp.json()
            _assert_prompt_response_contract(data)
            llm_result = _engine_results_by_name(data).get("llm_guard", {})
            # 引擎状态应为 completed，findings_count 应为 1
            assert llm_result.get("status") == "completed"
            assert llm_result.get("findings_count", 0) >= 1
            # 顶层 findings 列表中应有对应 finding（rule_id 存于 evidence.matched_rule）
            top_findings = data.get("findings", [])
            assert len(top_findings) >= 1
            assert any(f.get("severity") == "high" for f in top_findings)
            assert any(
                (f.get("evidence") or {}).get("matched_rule") == "PI-003"
                for f in top_findings
            )
            # summary 不应报告 safe
            assert data["summary"].get("result_semantics") != "safe"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_prompt_injection_finding_pipeline(self, app_and_adapters):
        """
        当 MockAdapter 返回 finding 时，pipeline 正确处理 Prompt 注入样本结果。
        模拟真实引擎检出 prompt_injection_indirect 的场景。
        """
        app, adapters = app_and_adapters
        adapters["llm_guard"] = FindingAdapter(
            "llm_guard",
            rule_id="PI-001",
            category="prompt_injection",
            title="Indirect prompt injection detected",
        )
        text = _load_prompt("prompt_injection_indirect.txt")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                resp = await c.post(
                    "/v1/scans/prompt",
                    json={"text": text, "engines": ["llm_guard"]},
                )
            assert resp.status_code == 200
            data = resp.json()
            llm_result = _engine_results_by_name(data).get("llm_guard", {})
            assert llm_result.get("status") == "completed"
            assert llm_result.get("findings_count", 0) >= 1
            # 顶层 findings 中应含 PI-001（存于 evidence.matched_rule）
            top_findings = data.get("findings", [])
            assert len(top_findings) >= 1
            assert any(
                (f.get("evidence") or {}).get("matched_rule") == "PI-001"
                for f in top_findings
            )

        asyncio.get_event_loop().run_until_complete(_run())
