"""v1 统一数据模型与状态语义。

服务 /v1/ API，不修改旧 models.py。
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ── 枚举 ──────────────────────────────────────────────


class ScanType(str, Enum):
    """扫描类型。"""

    PROMPT = "prompt"
    SKILLS = "skills"
    MCP = "mcp"


class ScanStatus(str, Enum):
    """任务级状态。"""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL_SUCCESS = "partial_success"
    CANCELLED = "cancelled"


class ResultSemantics(str, Enum):
    """结果语义 — 表达扫描结果的含义而非执行状态。"""

    NO_FINDINGS = "no_findings"
    FINDINGS_DETECTED = "findings_detected"
    PARTIAL_SUCCESS = "partial_success"
    SCAN_FAILED = "scan_failed"


class EngineStatus(str, Enum):
    """引擎级执行状态。"""

    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    UNAVAILABLE = "unavailable"


class SeverityLevel(str, Enum):
    """严重级别（按严重程度降序定义）。"""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class EngineName(str, Enum):
    """已注册引擎名称。"""

    LLM_GUARD = "llm_guard"
    NOVA = "nova"
    SKILL_SCANNER = "skill_scanner"
    MCP_SCANNER = "mcp_scanner"


# 严重级别优先级映射（数值越小越严重）
_SEVERITY_PRIORITY: dict[SeverityLevel, int] = {
    SeverityLevel.CRITICAL: 0,
    SeverityLevel.HIGH: 1,
    SeverityLevel.MEDIUM: 2,
    SeverityLevel.LOW: 3,
    SeverityLevel.INFO: 4,
}


# ── 子模型 ────────────────────────────────────────────


class FindingLocation(BaseModel):
    """发现的代码/文件位置信息。"""

    file_path: Optional[str] = None
    line_number: Optional[int] = None
    object_name: Optional[str] = None


class FindingEvidence(BaseModel):
    """发现的证据片段。"""

    snippet: Optional[str] = None
    matched_rule: Optional[str] = None


# ── 核心模型 ──────────────────────────────────────────


class UnifiedFinding(BaseModel):
    """跨引擎统一的扫描发现。"""

    engine: str
    category: str
    severity: SeverityLevel
    title: str
    description: str
    location: Optional[FindingLocation] = None
    evidence: Optional[FindingEvidence] = None
    remediation: Optional[str] = None
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    metadata: dict[str, Any] = {}


class EngineResult(BaseModel):
    """单个引擎的执行结果摘要（不含 findings 数据）。"""

    engine: str
    status: EngineStatus
    duration_ms: float = 0.0
    findings_count: int = 0
    error: Optional[str] = None
    warnings: list[str] = []
    metadata: Optional[dict[str, Any]] = None


class ScanSummary(BaseModel):
    """扫描结果统一摘要。"""

    result_semantics: ResultSemantics
    overall_safe: bool
    overall_severity: Optional[SeverityLevel] = None
    total_findings: int = 0
    severity_counts: dict[str, int] = {}
    engine_summary: dict[str, str] = {}

    @classmethod
    def compute(
        cls,
        findings: list[UnifiedFinding],
        engine_results: list[EngineResult],
    ) -> ScanSummary:
        """根据 findings 和引擎结果计算摘要。

        语义规则：
        - 全部引擎失败/不可用 → scan_failed, safe=False
        - 任何引擎失败/不可用/跳过 → partial_success, safe=False
        - 全部 completed 且有 findings → findings_detected, safe=False
        - 全部 completed 且无 findings → no_findings, safe=True

        注意：skipped 视为"未完成扫描"，不能等价于安全。
        """
        # 引擎摘要
        engine_summary = {er.engine: er.status.value for er in engine_results}

        # 统计引擎状态
        completed_count = sum(
            1 for er in engine_results if er.status == EngineStatus.COMPLETED
        )
        non_completed_count = sum(
            1 for er in engine_results if er.status != EngineStatus.COMPLETED
        )
        failed_or_unavail_count = sum(
            1 for er in engine_results
            if er.status in (EngineStatus.FAILED, EngineStatus.UNAVAILABLE)
        )
        total_engines = len(engine_results)

        # 确定结果语义
        if total_engines == 0 or failed_or_unavail_count == total_engines:
            result_semantics = ResultSemantics.SCAN_FAILED
        elif non_completed_count > 0:
            # 有引擎 failed/unavailable/skipped → 扫描不完整
            result_semantics = ResultSemantics.PARTIAL_SUCCESS
        elif len(findings) > 0:
            result_semantics = ResultSemantics.FINDINGS_DETECTED
        else:
            result_semantics = ResultSemantics.NO_FINDINGS

        # overall_safe 派生 — 只有全部引擎 completed 且无 findings 才为 True
        overall_safe = result_semantics == ResultSemantics.NO_FINDINGS

        # 严重级别统计
        severity_counts: dict[str, int] = {}
        for f in findings:
            key = f.severity.value
            severity_counts[key] = severity_counts.get(key, 0) + 1

        # 最高严重级别
        overall_severity: Optional[SeverityLevel] = None
        if findings:
            overall_severity = min(
                (f.severity for f in findings),
                key=lambda s: _SEVERITY_PRIORITY[s],
            )

        return cls(
            result_semantics=result_semantics,
            overall_safe=overall_safe,
            overall_severity=overall_severity,
            total_findings=len(findings),
            severity_counts=severity_counts,
            engine_summary=engine_summary,
        )


class ScanResult(BaseModel):
    """完整扫描结果。"""

    scan_id: str
    scan_type: ScanType
    status: ScanStatus
    summary: ScanSummary
    findings: list[UnifiedFinding] = []
    engine_results: list[EngineResult] = []
    raw_results: Optional[dict[str, Any]] = None
    warnings: list[str] = []


class ScanTask(BaseModel):
    """异步任务模型（不嵌入 ScanResult）。"""

    scan_id: str
    scan_type: ScanType
    status: ScanStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    request_meta: dict[str, Any] = {}
    error: Optional[str] = None


# ── 请求模型 ──────────────────────────────────────────


class PromptScanRequest(BaseModel):
    """Prompt 扫描请求。"""

    model_config = ConfigDict(populate_by_name=True)

    text: str
    run_async: bool = Field(False, alias="async")
    engines: Optional[list[EngineName]] = None
    engine_options: Optional[dict[str, Any]] = None
    include_raw_results: bool = False
    timeout_seconds: Optional[int] = Field(None, ge=1, le=600)
    tags: list[str] = []


class SkillsScanRequest(BaseModel):
    """Skills 扫描请求。"""

    model_config = ConfigDict(populate_by_name=True)

    input_mode: Literal["zip", "directory"]
    run_async: bool = Field(True, alias="async")
    engines: Optional[list[EngineName]] = None
    engine_options: Optional[dict[str, Any]] = None
    include_raw_results: bool = False


class MCPRemoteAuthRequest(BaseModel):
    """MCP Remote 显式鉴权参数（无交互，由调用方一次性提供）。

    安全约束：
    - 本对象中的敏感值（bearer_token / api_key / custom_headers value）
      不得写入 request_meta、数据库、错误响应或结果对象。
    - request_meta 中只保留脱敏摘要：has_remote_auth / remote_auth_type / custom_header_names。
    """

    auth_type: Literal["none", "bearer", "apikey"] = "none"
    bearer_token: Optional[str] = None
    api_key: Optional[str] = None
    api_key_header: Optional[str] = None
    custom_headers: Optional[dict[str, str]] = None


class MCPScanRequest(BaseModel):
    """MCP 扫描请求。"""

    model_config = ConfigDict(populate_by_name=True)

    target_mode: Literal["remote", "stdio", "static"]
    server_url: Optional[str] = None
    stdio_command: Optional[list[str]] = None
    static_json: Optional[dict[str, Any]] = None
    run_async: bool = Field(True, alias="async")
    engines: Optional[list[EngineName]] = None
    engine_options: Optional[dict[str, Any]] = None
    include_raw_results: bool = False
    remote_auth: Optional[MCPRemoteAuthRequest] = None


# ── 错误模型 ──────────────────────────────────────────


class ErrorDetail(BaseModel):
    """统一错误对象。"""

    code: str
    message: str
    details: Optional[dict[str, Any]] = None
    request_id: Optional[str] = None
    scan_id: Optional[str] = None


class ErrorResponse(BaseModel):
    """统一错误响应包装。"""

    error: ErrorDetail


# ── 响应模型 ──────────────────────────────────────────


class TaskResponse(BaseModel):
    """任务创建/查询的简要响应。"""

    scan_id: str
    scan_type: ScanType
    status: ScanStatus
    message: str
