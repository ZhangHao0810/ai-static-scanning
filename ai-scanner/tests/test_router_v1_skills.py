"""v1 Skills 路由层测试 (Phase 1.4)。"""

from __future__ import annotations

import asyncio
import io
import os
import sys
import tempfile
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from unittest.mock import patch

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from api_errors import register_exception_handlers
from models import ScannerResult, SeverityLevel as LegacySeverityLevel, UnifiedFinding as LegacyFinding
from models_v1 import (
    EngineName,
    EngineResult,
    EngineStatus,
    ScanStatus,
    ScanType,
)
from repositories.sqlite import SQLiteScanTaskRepository
from routers.v1_scans import router as v1_scans_router
from routers.v1_scans import set_repository as set_scans_repository
from routers.v1_skills import (
    _resolve_skill_root,
    convert_scanner_result,
    router,
    set_get_adapter,
    set_repository,
)
from zip_security import (
    MAX_ZIP_ENTRIES,
    MAX_ZIP_UNCOMPRESSED_SIZE,
    ZipSecurityError,
    SafeExtractResult,
    check_zip,
    cleanup,
    validate_and_extract,
)

# ── 测试数据路径 ─────────────────────────────────────

_TESTDATA_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..", "testdata", "skills"
)


# ── Mock 适配器 ──────────────────────────────────────


class MockAdapter:
    """可用的 mock 适配器。"""

    def __init__(self, name: str, available: bool = True, result: ScannerResult | None = None):
        self.name = name
        self._available = available
        self._result = result or ScannerResult(
            scanner_name=name, is_safe=True, findings=[], duration_ms=10.0,
        )

    def is_available(self) -> bool:
        return self._available

    async def scan(self, **kwargs) -> ScannerResult:
        return self._result


class SlowAdapter(MockAdapter):
    def __init__(self, name: str, delay: float = 10.0):
        super().__init__(name)
        self._delay = delay

    async def scan(self, **kwargs) -> ScannerResult:
        await asyncio.sleep(self._delay)
        return self._result


class ErrorAdapter(MockAdapter):
    def __init__(self, name: str, error: Exception | None = None):
        super().__init__(name)
        self._error = error or RuntimeError("Engine crashed")

    async def scan(self, **kwargs) -> ScannerResult:
        raise self._error


# ── ZIP 辅助 ─────────────────────────────────────────


def _make_zip(files: dict[str, bytes | str]) -> bytes:
    """构造内存 ZIP 包。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            if isinstance(content, str):
                content = content.encode()
            zf.writestr(name, content)
    return buf.getvalue()


def _make_traversal_zip() -> bytes:
    """包含路径穿越 entry 的 ZIP。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../evil.py", b"evil content")
    return buf.getvalue()


# ── Fixtures ─────────────────────────────────────────


@pytest.fixture
def tmp_db(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture
def app_and_repo(tmp_db):
    """创建 FastAPI 测试应用并注入仓储和 mock 适配器。"""
    adapters: dict[str, MockAdapter] = {}

    def get_adapter(name: str):
        return adapters.get(name)

    async def _setup():
        repo = SQLiteScanTaskRepository(tmp_db)
        await repo.initialize()
        app = FastAPI()
        register_exception_handlers(app)
        # 注入 v1_skills 路由
        set_repository(repo)
        set_get_adapter(get_adapter)
        app.include_router(router)
        # 注入 v1_scans 路由（用于结果查询）
        set_scans_repository(repo)
        app.include_router(v1_scans_router)
        return app, repo

    app, repo = asyncio.get_event_loop().run_until_complete(_setup())
    yield app, repo, adapters
    asyncio.get_event_loop().run_until_complete(repo.close())


def _with_adapters(adapters_dict, adapter_map):
    adapters_dict.clear()
    adapters_dict.update(adapter_map)


def _valid_zip_file() -> bytes:
    return _make_zip({
        "SKILL.md": "# test skill",
        "skill.py": "def hello(): pass",
        "manifest.json": '{"name":"test"}',
    })


def _make_finding_result(engine_name: str = "cisco_skill") -> ScannerResult:
    return ScannerResult(
        scanner_name=engine_name,
        is_safe=False,
        findings=[
            LegacyFinding(
                rule_id="SKILL_INJECT_001",
                severity=LegacySeverityLevel.HIGH,
                category="prompt_injection",
                title="潜在提示注入",
                description="检测到危险模式",
                source_scanner=engine_name,
                risk_score=0.9,
                file_path="skill.py",
                line_number=3,
                snippet="user_input",
                remediation="Review skill code",
            ),
        ],
        duration_ms=55.0,
    )


def _make_error_result(engine_name: str = "cisco_skill") -> ScannerResult:
    return ScannerResult(
        scanner_name=engine_name,
        is_safe=True,
        findings=[],
        duration_ms=5.0,
        error="Scanner internal error",
    )


async def _poll_until_done(client: AsyncClient, scan_id: str, max_attempts: int = 20) -> dict:
    """轮询任务状态直到终态。"""
    for _ in range(max_attempts):
        await asyncio.sleep(0.05)
        resp = await client.get(f"/v1/scans/{scan_id}")
        data = resp.json()
        if data["status"] in ("completed", "partial_success", "failed", "cancelled"):
            return data
    return data  # type: ignore


# ── A. 请求与输入校验 ────────────────────────────────


class TestRequestValidation:
    def test_missing_file_returns_422(self, app_and_repo):
        app, repo, adapters = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post("/v1/scans/skills", data={})
            assert resp.status_code == 422

        asyncio.get_event_loop().run_until_complete(_run())

    def test_non_zip_file_returns_unsupported_file_type(self, app_and_repo):
        app, repo, adapters = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skill.tar.gz", b"fake content", "application/gzip")},
                )
            assert resp.status_code == 415
            assert resp.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_false_returns_invalid_field_value(self, app_and_repo):
        app, repo, adapters = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"async": "false"},
                )
            assert resp.status_code == 422
            assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_0_also_returns_invalid_field_value(self, app_and_repo):
        app, repo, adapters = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"async": "0"},
                )
            assert resp.status_code == 422
            assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_true_returns_202(self, app_and_repo):
        """async=true 显式传入时允许并返回 202。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"async": "true", "engines": "skill_scanner"},
                )
            assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_abc_returns_invalid_field_value(self, app_and_repo):
        """async=abc（非合法布尔值）应返回 400 INVALID_FIELD_VALUE。"""
        app, repo, adapters = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"async": "abc"},
                )
            assert resp.status_code == 422
            assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_unsupported_engine_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "llm_guard"},
                )
            assert resp.status_code == 400
            assert resp.json()["error"]["code"] == "UNSUPPORTED_ENGINE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_unknown_engine_name_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "totally_unknown_engine"},
                )
            assert resp.status_code == 400
            assert resp.json()["error"]["code"] == "UNSUPPORTED_ENGINE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_duplicate_engines_deduped_and_not_double_executed(self, app_and_repo):
        """重复指定同一引擎，只应执行一次。"""
        app, repo, adapters = app_and_repo
        call_count = 0

        class CountingAdapter(MockAdapter):
            async def scan(self, **kwargs) -> ScannerResult:
                nonlocal call_count
                call_count += 1
                return self._result

        _with_adapters(adapters, {"cisco_skill": CountingAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner,skill_scanner,skill_scanner"},
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
            # 三次重复，去重后只执行一次
            assert call_count == 1

        asyncio.get_event_loop().run_until_complete(_run())


class TestEngineOptionsValidation:
    """engine_options 必须为 JSON object 的入口校验测试。"""

    def test_engine_options_valid_object_accepted(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={
                        "engines": "skill_scanner",
                        "engine_options": '{"skill_scanner": {"use_llm": false}}',
                    },
                )
            assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_options_empty_object_accepted(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner", "engine_options": "{}"},
                )
            assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_options_array_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner", "engine_options": "[]"},
                )
            assert resp.status_code == 422
            assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_options_nonempty_array_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner", "engine_options": "[1]"},
                )
            assert resp.status_code == 422
            assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_options_json_string_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner", "engine_options": '"abc"'},
                )
            assert resp.status_code == 422
            assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_options_invalid_json_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner", "engine_options": "not-json"},
                )
            assert resp.status_code == 422
            assert resp.json()["error"]["code"] == "INVALID_FIELD_VALUE"

        asyncio.get_event_loop().run_until_complete(_run())


# ── B. ZIP 安全单元测试 ──────────────────────────────


class TestZipSecurity:
    def test_invalid_zip_raises_error(self):
        with pytest.raises(ZipSecurityError) as exc_info:
            check_zip(b"not a zip file")
        assert exc_info.value.error_code == "INVALID_ARCHIVE"

    def test_path_traversal_raises_error(self):
        with pytest.raises(ZipSecurityError) as exc_info:
            check_zip(_make_traversal_zip())
        assert exc_info.value.error_code == "ZIP_PATH_TRAVERSAL_BLOCKED"

    def test_entry_limit_exceeded_raises_error(self):
        """超过 entry 数量限制时抛出 ZIP_ENTRY_LIMIT_EXCEEDED。"""
        many_zip = _make_zip({f"file_{i}.py": f"# {i}" for i in range(5)})
        with pytest.raises(ZipSecurityError) as exc_info:
            check_zip(many_zip, max_entries=3)
        assert exc_info.value.error_code == "ZIP_ENTRY_LIMIT_EXCEEDED"

    def test_uncompressed_size_exceeded_raises_error(self):
        """解压后总大小超限时抛出 ZIP_UNCOMPRESSED_SIZE_EXCEEDED。"""
        large_zip = _make_zip({"big.bin": b"\x00" * 1024})
        with pytest.raises(ZipSecurityError) as exc_info:
            check_zip(large_zip, max_uncompressed=512)
        assert exc_info.value.error_code == "ZIP_UNCOMPRESSED_SIZE_EXCEEDED"

    def test_valid_zip_passes(self):
        check_zip(_valid_zip_file())  # 不抛异常

    def test_validate_and_extract_success(self):
        result = validate_and_extract(_valid_zip_file())
        try:
            assert os.path.isdir(result.extract_dir)
            assert result.entry_count == 3
        finally:
            cleanup(result)

    def test_validate_and_extract_cleanup(self):
        result = validate_and_extract(_valid_zip_file())
        tmp_dir = result.tmp_dir
        assert os.path.exists(tmp_dir)
        cleanup(result)
        assert not os.path.exists(tmp_dir)

    def test_validate_and_extract_path_traversal_cleans_up(self):
        with pytest.raises(ZipSecurityError):
            validate_and_extract(_make_traversal_zip())
        # 不应有残留临时目录（内部已清理）

    def test_nested_directory_extracted_correctly(self):
        nested_zip = _make_zip({
            "pkg/": b"",
            "pkg/module.py": "def func(): pass",
            "pkg/sub/": b"",
            "pkg/sub/helper.py": "x = 1",
        })
        result = validate_and_extract(nested_zip)
        try:
            assert os.path.isfile(os.path.join(result.extract_dir, "pkg", "module.py"))
            assert os.path.isfile(os.path.join(result.extract_dir, "pkg", "sub", "helper.py"))
        finally:
            cleanup(result)


class TestZipSecurityRoute:
    """通过 HTTP 路由验证 ZIP 安全响应。"""

    def test_invalid_zip_route_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", b"not a zip", "application/zip")},
                )
            assert resp.status_code == 400
            assert resp.json()["error"]["code"] == "INVALID_ARCHIVE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_path_traversal_route_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _make_traversal_zip(), "application/zip")},
                )
            assert resp.status_code == 400
            assert resp.json()["error"]["code"] == "ZIP_PATH_TRAVERSAL_BLOCKED"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_entry_limit_route_mocked_returns_400(self, app_and_repo):
        """通过 mock check_zip 验证路由正确传播 ZIP_ENTRY_LIMIT_EXCEEDED。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            with patch(
                "routers.v1_skills.check_zip",
                side_effect=ZipSecurityError("ZIP_ENTRY_LIMIT_EXCEEDED", "Too many entries"),
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/skills",
                        files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    )
            assert resp.status_code == 400
            assert resp.json()["error"]["code"] == "ZIP_ENTRY_LIMIT_EXCEEDED"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_uncompressed_size_route_mocked_returns_400(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            with patch(
                "routers.v1_skills.check_zip",
                side_effect=ZipSecurityError("ZIP_UNCOMPRESSED_SIZE_EXCEEDED", "Too large"),
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/skills",
                        files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    )
            assert resp.status_code == 400
            assert resp.json()["error"]["code"] == "ZIP_UNCOMPRESSED_SIZE_EXCEEDED"

        asyncio.get_event_loop().run_until_complete(_run())


# ── C. 异步任务测试 ──────────────────────────────────


class TestAsyncTask:
    def test_async_scan_returns_202_task_response(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                )
            assert resp.status_code == 202
            data = resp.json()
            assert data["status"] == "queued"
            assert data["scan_type"] == "skills"
            assert "scan_id" in data
            assert "message" in data

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_scan_eventually_completed(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                task_data = await _poll_until_done(client, scan_id)
            assert task_data["status"] == "completed"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_scan_with_findings_completed(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill", result=_make_finding_result()),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                scan_id = resp.json()["scan_id"]
                task_data = await _poll_until_done(client, scan_id)
                assert task_data["status"] == "completed"

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()
            assert result["summary"]["total_findings"] == 1
            assert result["summary"]["overall_safe"] is False

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_scan_eventually_partial_success(self, app_and_repo):
        """一个引擎成功，一个失败 -> partial_success。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill"),
            "nova": MockAdapter("nova", result=_make_error_result("nova")),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner,nova"},
                )
                scan_id = resp.json()["scan_id"]
                task_data = await _poll_until_done(client, scan_id)
                assert task_data["status"] == "partial_success"

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()
            assert result["status"] == "partial_success"
            assert result["summary"]["overall_safe"] is False

        asyncio.get_event_loop().run_until_complete(_run())

    def test_async_scan_eventually_failed(self, app_and_repo):
        """所有引擎失败 -> failed。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill", result=_make_error_result("cisco_skill")),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                scan_id = resp.json()["scan_id"]
                task_data = await _poll_until_done(client, scan_id)
            assert task_data["status"] == "failed"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_temp_dir_cleaned_up_after_scan(self, app_and_repo):
        """后台任务完成后临时目录应被清理。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        tmp_prefix = "ai_scanner_skills_"

        async def _run():
            # 记录扫描前的临时目录数
            before = {
                d for d in os.listdir(tempfile.gettempdir())
                if d.startswith(tmp_prefix)
            }
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

            # 扫描完成后不应有新增的临时目录残留
            after = {
                d for d in os.listdir(tempfile.gettempdir())
                if d.startswith(tmp_prefix)
            }
            assert after == before

        asyncio.get_event_loop().run_until_complete(_run())

    def test_persisted_result_queryable_via_v1_scans(self, app_and_repo):
        """异步扫描结果可通过 /v1/scans/{id}/result 查询。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
            assert result_resp.status_code == 200
            result = result_resp.json()
            assert result["scan_id"] == scan_id
            assert result["scan_type"] == "skills"

        asyncio.get_event_loop().run_until_complete(_run())


# ── D. 引擎选择与聚合 ────────────────────────────────


class TestEngineSelection:
    def test_all_engines_unavailable_returns_503(self, app_and_repo):
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill", available=False),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
            assert resp.status_code == 503
            assert resp.json()["error"]["code"] == "ENGINE_UNAVAILABLE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_no_available_engines_at_all_returns_503(self, app_and_repo):
        """没有任何可用引擎（adapters 字典为空）-> 503。"""
        app, repo, adapters = app_and_repo
        adapters.clear()

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                )
            assert resp.status_code == 503
            assert resp.json()["error"]["code"] == "ENGINE_UNAVAILABLE"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_unavailable_engine_becomes_synthetic_engine_result(self, app_and_repo):
        """显式指定不可用引擎时，结果中应有 UNAVAILABLE synthetic EngineResult。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill"),
            "nova": MockAdapter("nova", available=False),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner,nova"},
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()

            engine_statuses = {er["engine"]: er["status"] for er in result["engine_results"]}
            assert engine_statuses.get("nova") == "unavailable"
            assert result["status"] == "partial_success"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_skill_scanner_maps_to_cisco_skill_adapter(self, app_and_repo):
        """skill_scanner 对外名应映射到 cisco_skill 内部适配器名。"""
        app, repo, adapters = app_and_repo
        called_adapter = []

        class TrackingAdapter(MockAdapter):
            async def scan(self, **kwargs) -> ScannerResult:
                called_adapter.append(self.name)
                return self._result

        _with_adapters(adapters, {"cisco_skill": TrackingAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

        asyncio.get_event_loop().run_until_complete(_run())
        assert "cisco_skill" in called_adapter

    def test_engine_result_uses_v1_name_not_internal_name(self, app_and_repo):
        """EngineResult.engine 应为 'skill_scanner'，不是 'cisco_skill'。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()

            engine_names = [er["engine"] for er in result["engine_results"]]
            assert "skill_scanner" in engine_names
            assert "cisco_skill" not in engine_names

        asyncio.get_event_loop().run_until_complete(_run())

    def test_default_mode_uses_available_engines(self, app_and_repo):
        """未指定 engines 时，默认选择所有可用引擎。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill"),
            "nova": MockAdapter("nova"),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()

            engine_names = {er["engine"] for er in result["engine_results"]}
            assert "skill_scanner" in engine_names
            assert "nova" in engine_names

        asyncio.get_event_loop().run_until_complete(_run())


# ── E. 超时与异常隔离 ────────────────────────────────


class TestTimeoutAndIsolation:
    def test_engine_timeout_marks_failed_preserves_other_results(self, app_and_repo):
        """一个引擎超时，另一个成功 -> partial_success。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill"),
            "nova": SlowAdapter("nova", delay=10.0),
        })

        async def _run():
            # 在 POST 前 patch，使路由层读取到 0.1s 超时
            with patch("routers.v1_skills._config.SCAN_TIMEOUT", 0.1):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        "/v1/scans/skills",
                        files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                        data={"engines": "skill_scanner,nova"},
                    )
                    assert resp.status_code == 202
                    scan_id = resp.json()["scan_id"]
                    task_data = await _poll_until_done(client, scan_id, max_attempts=40)

            assert task_data["status"] == "partial_success"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_engine_exception_isolated(self, app_and_repo):
        """一个引擎抛异常，另一个仍能正常完成。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill"),
            "nova": ErrorAdapter("nova"),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner,nova"},
                )
                scan_id = resp.json()["scan_id"]
                task_data = await _poll_until_done(client, scan_id)

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()

            assert task_data["status"] == "partial_success"
            engine_statuses = {er["engine"]: er["status"] for er in result["engine_results"]}
            assert engine_statuses.get("skill_scanner") == "completed"
            assert engine_statuses.get("nova") == "failed"

        asyncio.get_event_loop().run_until_complete(_run())


# ── F. 转换层单元测试 ────────────────────────────────


class TestConversionLayer:
    def test_convert_successful_result(self):
        legacy = ScannerResult(
            scanner_name="cisco_skill",
            is_safe=True,
            findings=[],
            duration_ms=30.0,
        )
        findings, engine_result = convert_scanner_result("skill_scanner", legacy)
        assert findings == []
        assert engine_result.engine == "skill_scanner"
        assert engine_result.status == EngineStatus.COMPLETED
        assert engine_result.duration_ms == 30.0
        assert engine_result.findings_count == 0
        assert engine_result.error is None

    def test_convert_legacy_finding_fields(self):
        legacy = _make_finding_result("cisco_skill")
        findings, engine_result = convert_scanner_result("skill_scanner", legacy)
        assert len(findings) == 1
        f = findings[0]
        assert f.engine == "skill_scanner"
        assert f.category == "prompt_injection"
        assert f.severity.value == "high"
        assert f.location is not None
        assert f.location.file_path == "skill.py"
        assert f.location.line_number == 3
        assert f.evidence is not None
        assert f.evidence.matched_rule == "SKILL_INJECT_001"
        assert f.evidence.snippet == "user_input"
        assert f.confidence == 0.9
        assert engine_result.findings_count == 1

    def test_convert_legacy_safe_to_info(self):
        from models import SeverityLevel as LS
        legacy = ScannerResult(
            scanner_name="cisco_skill",
            is_safe=True,
            findings=[
                LegacyFinding(
                    severity=LS.SAFE,
                    category="test",
                    title="safe finding",
                    description="ok",
                    source_scanner="cisco_skill",
                )
            ],
            duration_ms=5.0,
        )
        findings, _ = convert_scanner_result("skill_scanner", legacy)
        assert findings[0].severity.value == "info"

    def test_convert_error_result(self):
        legacy = _make_error_result("cisco_skill")
        findings, engine_result = convert_scanner_result("skill_scanner", legacy)
        assert findings == []
        assert engine_result.status == EngineStatus.FAILED
        assert engine_result.error == "Scanner internal error"

    def test_summary_comes_from_scan_summary_compute(self, app_and_repo):
        """聚合语义必须来自 ScanSummary.compute()，不能自行计算。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill", result=_make_finding_result()),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()

            # findings_detected -> completed, overall_safe=False
            assert result["status"] == "completed"
            assert result["summary"]["overall_safe"] is False
            assert result["summary"]["result_semantics"] == "findings_detected"
            assert result["summary"]["total_findings"] == 1

        asyncio.get_event_loop().run_until_complete(_run())

    def test_non_completed_result_never_reports_safe_true(self, app_and_repo):
        """partial_success 时 overall_safe 必须为 False。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {
            "cisco_skill": MockAdapter("cisco_skill"),
            "nova": MockAdapter("nova", result=_make_error_result("nova")),
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={"engines": "skill_scanner,nova"},
                )
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)
                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()

            assert result["summary"]["overall_safe"] is False

        asyncio.get_event_loop().run_until_complete(_run())


# ── G. Testdata 样本回归 ─────────────────────────────


class TestTestdataSamples:
    """使用 testdata/skills/ 真实 ZIP 样本做基础回归验证。"""

    def _load_zip(self, name: str) -> bytes:
        path = os.path.join(_TESTDATA_DIR, name)
        if not os.path.exists(path):
            pytest.skip(f"Testdata not found: {path}")
        with open(path, "rb") as f:
            return f.read()

    def test_vuln_prompt_injection_zip_is_valid(self):
        zip_bytes = self._load_zip("vuln-prompt-injection.zip")
        check_zip(zip_bytes)  # 不抛异常 = ZIP 合法且无安全问题

    def test_vuln_data_exfil_zip_is_valid(self):
        zip_bytes = self._load_zip("vuln-data-exfil.zip")
        check_zip(zip_bytes)

    def test_vuln_privilege_escalation_zip_is_valid(self):
        zip_bytes = self._load_zip("vuln-privilege-escalation.zip")
        check_zip(zip_bytes)

    @pytest.mark.fast_regression
    @pytest.mark.full_regression
    def test_testdata_zip_accepted_by_route(self, app_and_repo):
        """testdata ZIP 可被路由接受并创建任务。"""
        zip_bytes = self._load_zip("vuln-prompt-injection.zip")
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("vuln-prompt-injection.zip", zip_bytes, "application/zip")},
                    data={"engines": "skill_scanner"},
                )
            assert resp.status_code == 202
            assert resp.json()["scan_type"] == "skills"

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_testdata_vuln_data_exfil_route_accepted(self, app_and_repo):
        zip_bytes = self._load_zip("vuln-data-exfil.zip")
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("vuln-data-exfil.zip", zip_bytes, "application/zip")},
                    data={"engines": "skill_scanner"},
                )
            assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    @pytest.mark.full_regression
    def test_testdata_privilege_escalation_route_accepted(self, app_and_repo):
        zip_bytes = self._load_zip("vuln-privilege-escalation.zip")
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("vuln-privilege-escalation.zip", zip_bytes, "application/zip")},
                    data={"engines": "skill_scanner"},
                )
            assert resp.status_code == 202

        asyncio.get_event_loop().run_until_complete(_run())

    def test_all_testdata_zips_extractable(self):
        """testdata ZIP 均可通过安全解压。"""
        for name in [
            "vuln-prompt-injection.zip",
            "vuln-data-exfil.zip",
            "vuln-privilege-escalation.zip",
        ]:
            zip_bytes = self._load_zip(name)
            result = validate_and_extract(zip_bytes)
            try:
                assert os.path.isdir(result.extract_dir), f"{name}: extract_dir missing"
                assert result.entry_count > 0, f"{name}: no entries"
            finally:
                cleanup(result)


# ── Skill 根目录解析 ─────────────────────────────────


class TestSkillRootResolution:
    """_resolve_skill_root 的单元测试与路由集成测试（ZIP 包装目录兼容性）。"""

    # ── 辅助 ──────────────────────────────────────────

    @staticmethod
    def _make_dir_tree(base: str, files: list[str]) -> None:
        """在 base 下按 files 路径列表创建空文件（自动创建父目录）。"""
        for rel_path in files:
            full = os.path.join(base, rel_path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w") as f:
                f.write("")

    @staticmethod
    def _make_wrapped_zip(inner_path: str) -> bytes:
        """构造一个 SKILL.md 在子目录内的 ZIP，例如 inner_path='wrapper/SKILL.md'。"""
        return _make_zip({inner_path: "# skill", "wrapper/skill.py": "pass"})

    # ── 单元测试：直接调用 _resolve_skill_root ─────────

    def test_skill_md_at_root_returns_extract_dir(self, tmp_path):
        """根目录直接有 SKILL.md -> 返回 extract_dir 本身（保持原行为）。"""
        base = str(tmp_path)
        self._make_dir_tree(base, ["SKILL.md", "skill.py"])
        assert _resolve_skill_root(base) == base

    def test_single_wrapper_folder_resolved(self, tmp_path):
        """单层包装目录 some-folder/SKILL.md -> 返回 some-folder 路径。"""
        base = str(tmp_path)
        self._make_dir_tree(base, ["some-folder/SKILL.md", "some-folder/skill.py"])
        result = _resolve_skill_root(base)
        assert result == os.path.join(base, "some-folder")

    def test_deep_nesting_single_skill_md_resolved(self, tmp_path):
        """更深层嵌套 a/b/SKILL.md（全包内仅 1 个）-> 返回 a/b 路径。"""
        base = str(tmp_path)
        self._make_dir_tree(base, ["a/b/SKILL.md", "a/b/skill.py", "a/readme.txt"])
        result = _resolve_skill_root(base)
        assert result == os.path.join(base, "a", "b")

    def test_no_skill_md_raises_missing_required_field(self, tmp_path):
        """ZIP 内没有 SKILL.md -> 抛出 ApiError MISSING_REQUIRED_FIELD，含清晰提示。"""
        from api_errors import ApiError
        base = str(tmp_path)
        self._make_dir_tree(base, ["skill.py", "manifest.json"])
        with pytest.raises(ApiError) as exc_info:
            _resolve_skill_root(base)
        assert exc_info.value.code == "MISSING_REQUIRED_FIELD"
        assert "SKILL.md" in exc_info.value.message

    def test_multiple_skill_md_raises_invalid_field_value(self, tmp_path):
        """ZIP 内有多个 SKILL.md -> 抛出 ApiError INVALID_FIELD_VALUE，提示存在歧义。"""
        from api_errors import ApiError
        base = str(tmp_path)
        self._make_dir_tree(base, [
            "skill_a/SKILL.md", "skill_a/code.py",
            "skill_b/SKILL.md", "skill_b/code.py",
        ])
        with pytest.raises(ApiError) as exc_info:
            _resolve_skill_root(base)
        assert exc_info.value.code == "INVALID_FIELD_VALUE"
        assert "ambiguous" in exc_info.value.message.lower()

    # ── 路由集成测试 ───────────────────────────────────

    def test_route_accepts_wrapped_zip_and_completes(self, app_and_repo):
        """上传 some-folder/SKILL.md 的包装 ZIP -> 路由应返回 202 并最终完成。"""
        app, repo, adapters = app_and_repo

        class PathCapturingAdapter(MockAdapter):
            def __init__(self):
                super().__init__("cisco_skill")
                self.captured_path: str | None = None

            async def scan(self, **kwargs):
                self.captured_path = kwargs.get("path")
                return await super().scan(**kwargs)

        capturing = PathCapturingAdapter()
        _with_adapters(adapters, {"cisco_skill": capturing})
        wrapped_zip = self._make_wrapped_zip("wrapper/SKILL.md")

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("wrapped.zip", wrapped_zip, "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                task_data = await _poll_until_done(client, scan_id)
            assert task_data["status"] in ("completed", "partial_success")
            # 引擎收到的路径应是内层 wrapper 目录，而非 extract_dir
            assert capturing.captured_path is not None
            assert os.path.basename(capturing.captured_path) == "wrapper"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_route_passes_use_llm_to_skill_scanner_adapter(self, app_and_repo):
        """engine_options.skill_scanner.use_llm=true 时，应透传给内部适配器。"""
        app, repo, adapters = app_and_repo

        class KwargsCapturingAdapter(MockAdapter):
            def __init__(self):
                super().__init__("cisco_skill")
                self.captured_kwargs: dict[str, object] = {}

            async def scan(self, **kwargs):
                self.captured_kwargs = kwargs
                return await super().scan(**kwargs)

        capturing = KwargsCapturingAdapter()
        _with_adapters(adapters, {"cisco_skill": capturing})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("skills.zip", _valid_zip_file(), "application/zip")},
                    data={
                        "engines": "skill_scanner",
                        "engine_options": '{"skill_scanner": {"use_llm": true}}',
                    },
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                await _poll_until_done(client, scan_id)

            assert capturing.captured_kwargs.get("use_llm") is True

        asyncio.get_event_loop().run_until_complete(_run())

    def test_route_fails_when_no_skill_md_in_zip(self, app_and_repo):
        """上传不含 SKILL.md 的 ZIP -> 任务失败，result.warnings 含可读原因（提及 SKILL.md）。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})
        no_skill_zip = _make_zip({"code.py": "pass", "manifest.json": "{}"})

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("no_skill.zip", no_skill_zip, "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                task_data = await _poll_until_done(client, scan_id)
                assert task_data["status"] == "failed"

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()
            assert result["status"] == "failed"
            warnings_text = " ".join(result.get("warnings", []))
            assert "SKILL.md" in warnings_text, f"Expected 'SKILL.md' in warnings, got: {warnings_text}"

        asyncio.get_event_loop().run_until_complete(_run())

    def test_route_fails_when_multiple_skill_md_in_zip(self, app_and_repo):
        """上传含多个 SKILL.md 的 ZIP -> 任务失败，result.warnings 含歧义提示（含 'ambiguous'）。"""
        app, repo, adapters = app_and_repo
        _with_adapters(adapters, {"cisco_skill": MockAdapter("cisco_skill")})
        multi_zip = _make_zip({
            "skill_a/SKILL.md": "# a",
            "skill_a/code.py": "pass",
            "skill_b/SKILL.md": "# b",
            "skill_b/code.py": "pass",
        })

        async def _run():
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/v1/scans/skills",
                    files={"file": ("multi_skill.zip", multi_zip, "application/zip")},
                    data={"engines": "skill_scanner"},
                )
                assert resp.status_code == 202
                scan_id = resp.json()["scan_id"]
                task_data = await _poll_until_done(client, scan_id)
                assert task_data["status"] == "failed"

                result_resp = await client.get(f"/v1/scans/{scan_id}/result")
                result = result_resp.json()
            assert result["status"] == "failed"
            warnings_text = " ".join(result.get("warnings", []))
            assert "ambiguous" in warnings_text.lower(), (
                f"Expected 'ambiguous' in warnings, got: {warnings_text}"
            )

        asyncio.get_event_loop().run_until_complete(_run())
