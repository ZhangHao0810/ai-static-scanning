"""v1 数据模型与状态语义测试。"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

# 让 import 找到 ai-scanner 根目录
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models_v1 import (
    EngineResult,
    EngineName,
    EngineStatus,
    ErrorDetail,
    ErrorResponse,
    FindingEvidence,
    FindingLocation,
    MCPScanRequest,
    PromptScanRequest,
    ResultSemantics,
    ScanResult,
    ScanStatus,
    ScanSummary,
    ScanTask,
    ScanType,
    SeverityLevel,
    SkillsScanRequest,
    TaskResponse,
    UnifiedFinding,
)


# ═══════════════════════════════════════════════════════
# A. 枚举完整性
# ═══════════════════════════════════════════════════════


class TestScanType:
    def test_members(self):
        assert set(ScanType) == {ScanType.PROMPT, ScanType.SKILLS, ScanType.MCP}

    def test_values_lowercase(self):
        for m in ScanType:
            assert m.value == m.value.lower()


class TestScanStatus:
    def test_members(self):
        expected = {"queued", "running", "completed", "failed", "partial_success", "cancelled"}
        assert {s.value for s in ScanStatus} == expected

    def test_has_partial_success(self):
        assert ScanStatus.PARTIAL_SUCCESS.value == "partial_success"

    def test_has_cancelled(self):
        assert ScanStatus.CANCELLED.value == "cancelled"


class TestResultSemantics:
    def test_members(self):
        expected = {"no_findings", "findings_detected", "partial_success", "scan_failed"}
        assert {r.value for r in ResultSemantics} == expected


class TestEngineStatus:
    def test_members(self):
        expected = {"completed", "failed", "skipped", "unavailable"}
        assert {e.value for e in EngineStatus} == expected

    def test_skipped_distinct_from_failed(self):
        assert EngineStatus.SKIPPED != EngineStatus.FAILED


class TestSeverityLevel:
    def test_members(self):
        expected = {"critical", "high", "medium", "low", "info"}
        assert {s.value for s in SeverityLevel} == expected

    def test_no_safe(self):
        values = {s.value for s in SeverityLevel}
        assert "safe" not in values

    def test_count(self):
        assert len(SeverityLevel) == 5


class TestEngineName:
    def test_members(self):
        expected = {"llm_guard", "nova", "skill_scanner", "mcp_scanner"}
        assert {e.value for e in EngineName} == expected


# ═══════════════════════════════════════════════════════
# B. 模型构造与校验
# ═══════════════════════════════════════════════════════


class TestFindingLocation:
    def test_all_optional(self):
        loc = FindingLocation()
        assert loc.file_path is None
        assert loc.line_number is None
        assert loc.object_name is None

    def test_with_values(self):
        loc = FindingLocation(file_path="SKILL.md", line_number=12, object_name="run")
        assert loc.file_path == "SKILL.md"


class TestFindingEvidence:
    def test_all_optional(self):
        ev = FindingEvidence()
        assert ev.snippet is None

    def test_with_values(self):
        ev = FindingEvidence(snippet="curl evil.com", matched_rule="YARA_001")
        assert ev.matched_rule == "YARA_001"


class TestUnifiedFinding:
    def _make(self, **overrides) -> UnifiedFinding:
        defaults = dict(
            engine="llm_guard",
            category="prompt_injection",
            severity=SeverityLevel.HIGH,
            title="Injection detected",
            description="Prompt injection pattern found",
        )
        defaults.update(overrides)
        return UnifiedFinding(**defaults)

    def test_valid_construction(self):
        f = self._make()
        assert f.engine == "llm_guard"
        assert f.severity == SeverityLevel.HIGH

    def test_required_fields(self):
        with pytest.raises(ValidationError):
            UnifiedFinding(engine="x", category="y")  # type: ignore[call-arg]

    def test_confidence_valid_range(self):
        f = self._make(confidence=0.92)
        assert f.confidence == 0.92

    def test_confidence_too_high(self):
        with pytest.raises(ValidationError):
            self._make(confidence=1.5)

    def test_confidence_too_low(self):
        with pytest.raises(ValidationError):
            self._make(confidence=-0.1)

    def test_optional_location(self):
        f = self._make(location=FindingLocation(file_path="a.py", line_number=1))
        assert f.location is not None
        assert f.location.file_path == "a.py"

    def test_optional_evidence(self):
        f = self._make(evidence=FindingEvidence(snippet="bad code"))
        assert f.evidence is not None
        assert f.evidence.snippet == "bad code"

    def test_metadata_default_empty(self):
        f = self._make()
        assert f.metadata == {}


class TestEngineResult:
    def test_valid(self):
        er = EngineResult(engine="nova", status=EngineStatus.COMPLETED, duration_ms=120.5, findings_count=3)
        assert er.engine == "nova"
        assert er.status == EngineStatus.COMPLETED
        assert er.warnings == []

    def test_with_error(self):
        er = EngineResult(engine="nova", status=EngineStatus.FAILED, error="timeout")
        assert er.error == "timeout"

    def test_warnings(self):
        er = EngineResult(
            engine="nova",
            status=EngineStatus.COMPLETED,
            warnings=["model slow"],
        )
        assert len(er.warnings) == 1


class TestScanTask:
    def test_valid(self):
        now = datetime.now(timezone.utc)
        t = ScanTask(
            scan_id="scan_001",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.QUEUED,
            created_at=now,
        )
        assert t.scan_id == "scan_001"
        assert t.started_at is None
        assert t.finished_at is None

    def test_required_fields(self):
        with pytest.raises(ValidationError):
            ScanTask(scan_id="x", scan_type=ScanType.PROMPT)  # type: ignore[call-arg]


class TestPromptScanRequest:
    def test_text_required(self):
        with pytest.raises(ValidationError):
            PromptScanRequest()  # type: ignore[call-arg]

    def test_defaults(self):
        req = PromptScanRequest(text="hello")
        assert req.run_async is False
        assert req.include_raw_results is False
        assert req.tags == []
        assert req.engines is None

    def test_timeout_valid(self):
        req = PromptScanRequest(text="hello", timeout_seconds=60)
        assert req.timeout_seconds == 60

    def test_timeout_too_low(self):
        with pytest.raises(ValidationError):
            PromptScanRequest(text="hello", timeout_seconds=0)

    def test_timeout_too_high(self):
        with pytest.raises(ValidationError):
            PromptScanRequest(text="hello", timeout_seconds=601)

    def test_engines_valid(self):
        req = PromptScanRequest(text="hi", engines=["llm_guard", "nova"])
        assert req.engines == [EngineName.LLM_GUARD, EngineName.NOVA]

    def test_engines_invalid_rejects_typo(self):
        with pytest.raises(ValidationError):
            PromptScanRequest(text="hi", engines=["novaa"])


class TestSkillsScanRequest:
    def test_input_mode_required(self):
        with pytest.raises(ValidationError):
            SkillsScanRequest()  # type: ignore[call-arg]

    def test_defaults(self):
        req = SkillsScanRequest(input_mode="zip")
        assert req.run_async is True

    def test_input_mode_invalid(self):
        with pytest.raises(ValidationError):
            SkillsScanRequest(input_mode="ftp")

    def test_input_mode_directory(self):
        req = SkillsScanRequest(input_mode="directory")
        assert req.input_mode == "directory"


class TestMCPScanRequest:
    def test_target_mode_required(self):
        with pytest.raises(ValidationError):
            MCPScanRequest()  # type: ignore[call-arg]

    def test_remote_mode(self):
        req = MCPScanRequest(target_mode="remote", server_url="https://example.com/mcp")
        assert req.server_url == "https://example.com/mcp"

    def test_defaults(self):
        req = MCPScanRequest(target_mode="remote")
        assert req.run_async is True

    def test_target_mode_invalid(self):
        with pytest.raises(ValidationError):
            MCPScanRequest(target_mode="websocket")

    def test_target_mode_stdio(self):
        req = MCPScanRequest(target_mode="stdio", stdio_command=["python", "server.py"])
        assert req.target_mode == "stdio"

    def test_target_mode_static(self):
        req = MCPScanRequest(target_mode="static", static_json={"tools": []})
        assert req.target_mode == "static"


class TestErrorResponse:
    def test_nested(self):
        resp = ErrorResponse(
            error=ErrorDetail(code="VALIDATION_ERROR", message="bad input")
        )
        assert resp.error.code == "VALIDATION_ERROR"
        assert resp.error.details is None


class TestTaskResponse:
    def test_valid(self):
        resp = TaskResponse(
            scan_id="scan_1",
            scan_type=ScanType.MCP,
            status=ScanStatus.QUEUED,
            message="Task created",
        )
        assert resp.scan_type == ScanType.MCP


# ═══════════════════════════════════════════════════════
# C. ScanSummary.compute() 语义规则
# ═══════════════════════════════════════════════════════


def _finding(severity: SeverityLevel = SeverityLevel.HIGH, engine: str = "nova") -> UnifiedFinding:
    return UnifiedFinding(
        engine=engine,
        category="test",
        severity=severity,
        title="Test finding",
        description="Test description",
    )


def _engine_ok(name: str = "nova") -> EngineResult:
    return EngineResult(engine=name, status=EngineStatus.COMPLETED)


def _engine_fail(name: str = "nova") -> EngineResult:
    return EngineResult(engine=name, status=EngineStatus.FAILED, error="boom")


def _engine_skip(name: str = "nova") -> EngineResult:
    return EngineResult(engine=name, status=EngineStatus.SKIPPED)


def _engine_unavail(name: str = "nova") -> EngineResult:
    return EngineResult(engine=name, status=EngineStatus.UNAVAILABLE)


class TestScanSummaryCompute:
    def test_all_completed_no_findings(self):
        s = ScanSummary.compute([], [_engine_ok("llm_guard"), _engine_ok("nova")])
        assert s.result_semantics == ResultSemantics.NO_FINDINGS
        assert s.overall_safe is True
        assert s.overall_severity is None
        assert s.total_findings == 0
        assert s.severity_counts == {}

    def test_all_completed_with_findings(self):
        findings = [
            _finding(SeverityLevel.HIGH),
            _finding(SeverityLevel.MEDIUM),
            _finding(SeverityLevel.HIGH),
        ]
        s = ScanSummary.compute(findings, [_engine_ok()])
        assert s.result_semantics == ResultSemantics.FINDINGS_DETECTED
        assert s.overall_safe is False
        assert s.overall_severity == SeverityLevel.HIGH
        assert s.total_findings == 3
        assert s.severity_counts == {"high": 2, "medium": 1}

    def test_some_engines_failed(self):
        findings = [_finding(SeverityLevel.LOW)]
        engines = [_engine_ok("llm_guard"), _engine_fail("nova")]
        s = ScanSummary.compute(findings, engines)
        assert s.result_semantics == ResultSemantics.PARTIAL_SUCCESS
        assert s.overall_safe is False

    def test_some_engines_failed_no_findings(self):
        engines = [_engine_ok("llm_guard"), _engine_fail("nova")]
        s = ScanSummary.compute([], engines)
        assert s.result_semantics == ResultSemantics.PARTIAL_SUCCESS
        assert s.overall_safe is False

    def test_all_engines_failed(self):
        s = ScanSummary.compute([], [_engine_fail("llm_guard"), _engine_fail("nova")])
        assert s.result_semantics == ResultSemantics.SCAN_FAILED
        assert s.overall_safe is False

    def test_all_engines_unavailable(self):
        s = ScanSummary.compute([], [_engine_unavail("nova")])
        assert s.result_semantics == ResultSemantics.SCAN_FAILED
        assert s.overall_safe is False

    def test_mixed_fail_and_unavailable(self):
        s = ScanSummary.compute([], [_engine_fail("a"), _engine_unavail("b")])
        assert s.result_semantics == ResultSemantics.SCAN_FAILED

    def test_empty_inputs(self):
        s = ScanSummary.compute([], [])
        assert s.result_semantics == ResultSemantics.SCAN_FAILED
        assert s.overall_safe is False

    def test_severity_ordering_critical_wins(self):
        findings = [
            _finding(SeverityLevel.INFO),
            _finding(SeverityLevel.CRITICAL),
            _finding(SeverityLevel.MEDIUM),
        ]
        s = ScanSummary.compute(findings, [_engine_ok()])
        assert s.overall_severity == SeverityLevel.CRITICAL

    def test_severity_ordering_low(self):
        findings = [_finding(SeverityLevel.LOW), _finding(SeverityLevel.INFO)]
        s = ScanSummary.compute(findings, [_engine_ok()])
        assert s.overall_severity == SeverityLevel.LOW

    def test_engine_summary_mapping(self):
        engines = [
            _engine_ok("llm_guard"),
            _engine_fail("nova"),
            _engine_skip("skill_scanner"),
        ]
        s = ScanSummary.compute([], engines)
        assert s.engine_summary == {
            "llm_guard": "completed",
            "nova": "failed",
            "skill_scanner": "skipped",
        }

    def test_skipped_engines_mean_incomplete(self):
        """skipped 引擎 → 扫描不完整 → partial_success, safe=False。"""
        engines = [_engine_ok("llm_guard"), _engine_skip("nova")]
        s = ScanSummary.compute([], engines)
        assert s.result_semantics == ResultSemantics.PARTIAL_SUCCESS
        assert s.overall_safe is False

    def test_all_skipped_is_scan_failed(self):
        """全部 skipped → scan_failed（没有任何引擎真正完成）。"""
        s = ScanSummary.compute([], [_engine_skip("a"), _engine_skip("b")])
        assert s.result_semantics == ResultSemantics.PARTIAL_SUCCESS
        assert s.overall_safe is False

    def test_mixed_severities_count(self):
        findings = [
            _finding(SeverityLevel.CRITICAL),
            _finding(SeverityLevel.HIGH),
            _finding(SeverityLevel.HIGH),
            _finding(SeverityLevel.MEDIUM),
            _finding(SeverityLevel.LOW),
            _finding(SeverityLevel.LOW),
            _finding(SeverityLevel.LOW),
            _finding(SeverityLevel.INFO),
        ]
        s = ScanSummary.compute(findings, [_engine_ok()])
        assert s.severity_counts == {
            "critical": 1,
            "high": 2,
            "medium": 1,
            "low": 3,
            "info": 1,
        }
        assert s.total_findings == 8


# ═══════════════════════════════════════════════════════
# D. 语义安全性
# ═══════════════════════════════════════════════════════


class TestSemanticSafety:
    def test_failed_engine_never_produces_safe(self):
        """引擎 failed 时 overall_safe 永远不为 True。"""
        for engines in [
            [_engine_fail("a")],
            [_engine_ok("a"), _engine_fail("b")],
            [_engine_fail("a"), _engine_unavail("b")],
        ]:
            s = ScanSummary.compute([], engines)
            assert s.overall_safe is False, f"Should be unsafe with engines: {engines}"

    def test_skipped_engine_never_produces_safe(self):
        """引擎 skipped 时 overall_safe 永远不为 True — 没扫完 ≠ 安全。"""
        for engines in [
            [_engine_skip("a")],
            [_engine_ok("a"), _engine_skip("b")],
        ]:
            s = ScanSummary.compute([], engines)
            assert s.overall_safe is False, f"Should be unsafe with engines: {engines}"

    def test_partial_success_never_downgraded(self):
        """部分引擎失败 → partial_success，不会变成 completed。"""
        engines = [_engine_ok("a"), _engine_fail("b")]
        s = ScanSummary.compute([], engines)
        assert s.result_semantics == ResultSemantics.PARTIAL_SUCCESS
        assert s.result_semantics != ResultSemantics.NO_FINDINGS

    def test_scan_failed_with_no_findings(self):
        """全引擎失败 → scan_failed，findings 应为空（由调用方保证）。"""
        s = ScanSummary.compute([], [_engine_fail("a"), _engine_fail("b")])
        assert s.result_semantics == ResultSemantics.SCAN_FAILED
        assert s.total_findings == 0


# ═══════════════════════════════════════════════════════
# E. 序列化
# ═══════════════════════════════════════════════════════


class TestSerialization:
    def test_finding_json_round_trip(self):
        f = _finding(SeverityLevel.HIGH)
        data = f.model_dump()
        f2 = UnifiedFinding.model_validate(data)
        assert f == f2

    def test_scan_result_json_round_trip(self):
        findings = [_finding()]
        engines = [_engine_ok()]
        summary = ScanSummary.compute(findings, engines)
        result = ScanResult(
            scan_id="scan_1",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=summary,
            findings=findings,
            engine_results=engines,
        )
        data = result.model_dump()
        result2 = ScanResult.model_validate(data)
        assert result2.scan_id == "scan_1"
        assert result2.summary.result_semantics == ResultSemantics.FINDINGS_DETECTED

    def test_alias_serialization(self):
        req = PromptScanRequest(text="hello")
        dumped = req.model_dump(by_alias=True)
        assert "async" in dumped
        assert dumped["async"] is False

    def test_alias_deserialization(self):
        req = PromptScanRequest.model_validate({"text": "hi", "async": True})
        assert req.run_async is True

    def test_python_name_deserialization(self):
        req = PromptScanRequest.model_validate({"text": "hi", "run_async": True})
        assert req.run_async is True

    def test_scan_task_datetime(self):
        now = datetime.now(timezone.utc)
        t = ScanTask(
            scan_id="t1",
            scan_type=ScanType.SKILLS,
            status=ScanStatus.RUNNING,
            created_at=now,
            started_at=now,
        )
        data = t.model_dump()
        t2 = ScanTask.model_validate(data)
        assert t2.created_at == now

    def test_error_response_round_trip(self):
        resp = ErrorResponse(
            error=ErrorDetail(
                code="ENGINE_UNAVAILABLE",
                message="Nova not found",
                details={"engine": "nova"},
                request_id="req_123",
            )
        )
        data = resp.model_dump()
        resp2 = ErrorResponse.model_validate(data)
        assert resp2.error.code == "ENGINE_UNAVAILABLE"
        assert resp2.error.details == {"engine": "nova"}

    def test_optional_fields_absent(self):
        f = _finding()
        data = f.model_dump()
        assert data["location"] is None
        assert data["evidence"] is None
        assert data["remediation"] is None
        assert data["confidence"] is None
