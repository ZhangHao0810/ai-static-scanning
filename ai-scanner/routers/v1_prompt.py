"""v1 Prompt 扫描路由 (Phase 1.3 / 1.6)。

POST /v1/scans/prompt — 同步/异步 Prompt 扫描，接入 llm_guard / nova。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import JSONResponse

from api_errors import ApiError
from auth import require_api_key
from models import ScannerResult, SeverityLevel as LegacySeverityLevel
from models_v1 import (
    EngineName,
    EngineResult,
    EngineStatus,
    FindingEvidence,
    FindingLocation,
    PromptScanRequest,
    ResultSemantics,
    ScanResult,
    ScanStatus,
    ScanSummary,
    ScanType,
    SeverityLevel,
    TaskResponse,
    UnifiedFinding,
)
from repositories.base import ScanTaskRepository
from repositories.helpers import (
    complete_scan_task,
    create_scan_task,
    fail_scan_task,
    start_scan_task,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["v1-prompt"])

# ── 依赖注入 ─────────────────────────────────────────

_repo: ScanTaskRepository | None = None
_get_adapter_fn = None  # main.py 注入的 get_adapter 函数
_response_translator = None  # 响应翻译器（可选）


def set_repository(repo: ScanTaskRepository) -> None:
    global _repo
    _repo = repo


def set_get_adapter(fn) -> None:
    """注入 main.py 的 get_adapter 函数，用于获取适配器实例。"""
    global _get_adapter_fn
    _get_adapter_fn = fn


def set_response_translator(translator) -> None:
    """注入响应翻译器（可选）。"""
    global _response_translator
    _response_translator = translator


def _get_repo() -> ScanTaskRepository:
    assert _repo is not None, "Repository not initialized"
    return _repo


# ── 常量 ──────────────────────────────────────────────

_PROMPT_ENGINES: set[EngineName] = {EngineName.LLM_GUARD, EngineName.NOVA}
_MAX_TEXT_LENGTH = 200_000


# ── legacy -> v1 转换 ────────────────────────────────

# legacy SeverityLevel.SAFE 在 v1 中不存在，映射为 INFO
_SEVERITY_MAP: dict[str, SeverityLevel] = {
    "critical": SeverityLevel.CRITICAL,
    "high": SeverityLevel.HIGH,
    "medium": SeverityLevel.MEDIUM,
    "low": SeverityLevel.LOW,
    "info": SeverityLevel.INFO,
    "safe": SeverityLevel.INFO,
}


def convert_scanner_result(
    engine_name: str,
    legacy_result: ScannerResult,
) -> tuple[list[UnifiedFinding], EngineResult]:
    """将 legacy ScannerResult 转为 v1 UnifiedFinding 列表 + EngineResult。"""
    # 引擎状态
    if legacy_result.error is not None:
        status = EngineStatus.FAILED
    else:
        status = EngineStatus.COMPLETED

    # 转换 findings
    findings: list[UnifiedFinding] = []
    for lf in legacy_result.findings:
        # severity 映射
        severity = _SEVERITY_MAP.get(lf.severity.value, SeverityLevel.INFO)

        # location
        location = None
        if lf.file_path or lf.line_number:
            location = FindingLocation(
                file_path=lf.file_path,
                line_number=lf.line_number,
            )

        # evidence
        evidence = None
        if lf.snippet or lf.rule_id:
            evidence = FindingEvidence(
                snippet=lf.snippet,
                matched_rule=lf.rule_id,
            )

        findings.append(
            UnifiedFinding(
                engine=engine_name,
                category=lf.category,
                severity=severity,
                title=lf.title,
                description=lf.description,
                location=location,
                evidence=evidence,
                remediation=lf.remediation,
                confidence=lf.risk_score,
                metadata=lf.metadata,
            )
        )

    engine_result = EngineResult(
        engine=engine_name,
        status=status,
        duration_ms=legacy_result.duration_ms,
        findings_count=len(findings),
        error=legacy_result.error,
    )

    return findings, engine_result


# ── 引擎执行 ─────────────────────────────────────────


async def _execute_one_engine(
    engine_name: str,
    adapter,
    call_kwargs: dict[str, Any],
    timeout: float,
) -> ScannerResult:
    """单引擎超时包装：成功返回 ScannerResult，超时/异常也返回 ScannerResult(error=稳定错误码)。"""
    try:
        return await asyncio.wait_for(
            adapter.scan(**call_kwargs),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        logger.warning("Engine %s timed out after %.1fs", engine_name, timeout)
        return ScannerResult(
            scanner_name=engine_name,
            is_safe=True,
            findings=[],
            duration_ms=timeout * 1000,
            error="Engine execution timed out",
        )
    except Exception:
        logger.exception("Engine %s raised an unexpected exception", engine_name)
        return ScannerResult(
            scanner_name=engine_name,
            is_safe=True,
            findings=[],
            duration_ms=0,
            error="Engine execution failed",
        )


def _build_call_kwargs(
    engine_name: EngineName,
    text: str,
    engine_options: dict[str, Any] | None,
) -> dict[str, Any]:
    """为各引擎构造调用参数。"""
    if engine_name == EngineName.LLM_GUARD:
        kwargs: dict[str, Any] = {"text": text}
        if engine_options and "llm_guard" in engine_options:
            opts = engine_options["llm_guard"]
            if "scanner_names" in opts:
                kwargs["scanner_names"] = opts["scanner_names"]
        return kwargs
    elif engine_name == EngineName.NOVA:
        return {"scan_type": "prompt", "text": text}
    return {"text": text}


# ── 核心扫描流程 ─────────────────────────────────────


async def _run_scan(
    scan_id: str,
    request: PromptScanRequest,
    executable_engines: list[EngineName],
    unavailable_engine_results: list[EngineResult],
) -> ScanResult:
    """执行引擎扫描、转换、聚合，返回 ScanResult。"""
    import config as _cfg
    timeout = request.timeout_seconds or _cfg.SCAN_TIMEOUT

    # 并发执行所有可执行引擎
    tasks = []
    for eng in executable_engines:
        adapter = _get_adapter_fn(eng.value)
        call_kwargs = _build_call_kwargs(eng, request.text, request.engine_options)
        tasks.append(
            _execute_one_engine(eng.value, adapter, call_kwargs, timeout)
        )

    legacy_results: list[ScannerResult] = await asyncio.gather(*tasks)

    # 转换 legacy -> v1
    all_findings: list[UnifiedFinding] = []
    all_engine_results: list[EngineResult] = list(unavailable_engine_results)
    raw_results: dict[str, Any] = {}

    for eng, legacy_res in zip(executable_engines, legacy_results):
        findings, engine_result = convert_scanner_result(eng.value, legacy_res)
        all_findings.extend(findings)
        all_engine_results.append(engine_result)
        if request.include_raw_results:
            raw_results[eng.value] = legacy_res.model_dump()

    # 聚合
    summary = ScanSummary.compute(all_findings, all_engine_results)

    # result_semantics -> ScanStatus 映射
    _STATUS_MAP = {
        ResultSemantics.NO_FINDINGS: ScanStatus.COMPLETED,
        ResultSemantics.FINDINGS_DETECTED: ScanStatus.COMPLETED,
        ResultSemantics.PARTIAL_SUCCESS: ScanStatus.PARTIAL_SUCCESS,
        ResultSemantics.SCAN_FAILED: ScanStatus.FAILED,
    }
    scan_status = _STATUS_MAP[summary.result_semantics]

    result = ScanResult(
        scan_id=scan_id,
        scan_type=ScanType.PROMPT,
        status=scan_status,
        summary=summary,
        findings=all_findings,
        engine_results=all_engine_results,
        raw_results=raw_results if request.include_raw_results else None,
        warnings=[],
    )

    # 翻译响应（如果启用）
    if _response_translator is not None:
        try:
            result = await _response_translator.translate(result)
        except Exception:
            logger.exception("Response translation failed, returning original result")

    return result


# ── 引擎选择 ─────────────────────────────────────────


def _select_engines(
    request: PromptScanRequest,
) -> tuple[list[EngineName], list[EngineResult], str | None]:
    """返回 (可执行引擎列表, 不可用引擎的 synthetic EngineResult 列表, 错误信息)。

    错误信息非 None 时应直接返回错误响应。
    """
    # 校验：指定的引擎是否都属于 Prompt 支持列表
    if request.engines is not None:
        for eng in request.engines:
            if eng not in _PROMPT_ENGINES:
                return [], [], f"Engine '{eng.value}' is not supported for prompt scanning"

    # 确定候选引擎（去重，保留原顺序）
    if request.engines is not None:
        seen: set[EngineName] = set()
        candidate_engines: list[EngineName] = []
        for eng in request.engines:
            if eng not in seen:
                seen.add(eng)
                candidate_engines.append(eng)
    else:
        candidate_engines = list(_PROMPT_ENGINES)

    # 区分可用/不可用
    executable: list[EngineName] = []
    unavailable_results: list[EngineResult] = []

    for eng in candidate_engines:
        adapter = _get_adapter_fn(eng.value) if _get_adapter_fn else None
        if adapter is not None and adapter.is_available():
            executable.append(eng)
        elif request.engines is not None:
            # 显式指定但不可用 -> synthetic EngineResult
            unavailable_results.append(
                EngineResult(
                    engine=eng.value,
                    status=EngineStatus.UNAVAILABLE,
                    duration_ms=0.0,
                    findings_count=0,
                    error="Engine is unavailable",
                )
            )

    return executable, unavailable_results, None


# ── 异步后台任务 ─────────────────────────────────────


async def _background_scan(
    scan_id: str,
    request: PromptScanRequest,
    executable_engines: list[EngineName],
    unavailable_engine_results: list[EngineResult],
) -> None:
    """异步模式的后台扫描任务，带顶层 try/except 兜底。"""
    repo = _get_repo()
    try:
        await start_scan_task(repo, scan_id)
        result = await _run_scan(scan_id, request, executable_engines, unavailable_engine_results)

        if result.status == ScanStatus.FAILED:
            await fail_scan_task(repo, scan_id, "All engines failed", result)
        else:
            await complete_scan_task(repo, scan_id, result, result.status)
    except Exception:
        logger.exception("Background scan %s failed unexpectedly", scan_id)
        try:
            await fail_scan_task(repo, scan_id, "INTERNAL_ERROR")
        except Exception:
            logger.exception("Failed to mark task %s as failed", scan_id)


# ── 路由 ─────────────────────────────────────────────


@router.post("/v1/scans/prompt", dependencies=[Depends(require_api_key)])
async def scan_prompt(
    request: PromptScanRequest,
    background_tasks: BackgroundTasks,
):
    """POST /v1/scans/prompt — 同步或异步 Prompt 扫描。"""

    # ── 业务校验 ──
    if not request.text.strip():
        raise ApiError("EMPTY_INPUT", "Text must not be empty or whitespace-only")

    if len(request.text) > _MAX_TEXT_LENGTH:
        raise ApiError("TEXT_TOO_LONG", f"Text length exceeds maximum of {_MAX_TEXT_LENGTH} characters")

    # ── 引擎选择 ──
    executable, unavailable_results, err = _select_engines(request)

    if err is not None:
        raise ApiError("UNSUPPORTED_ENGINE", err)

    if not executable:
        raise ApiError("ENGINE_UNAVAILABLE", "No available engines for prompt scanning")

    # ── request_meta ──
    request_meta = {
        "engines": [e.value for e in executable] + [er.engine for er in unavailable_results],
        "text_length": len(request.text),
        "async": request.run_async,
        "include_raw_results": request.include_raw_results,
        "requested_engines_explicit": request.engines is not None,
    }

    repo = _get_repo()

    if request.run_async:
        # ── 异步模式 ──
        task = await create_scan_task(repo, ScanType.PROMPT, request_meta)
        background_tasks.add_task(
            _background_scan, task.scan_id, request, executable, unavailable_results,
        )
        return JSONResponse(
            status_code=202,
            content=TaskResponse(
                scan_id=task.scan_id,
                scan_type=ScanType.PROMPT,
                status=ScanStatus.QUEUED,
                message="Scan task created, use GET /v1/scans/{scan_id} to check status",
            ).model_dump(),
        )
    else:
        # ── 同步模式 ──
        task = await create_scan_task(repo, ScanType.PROMPT, request_meta)
        await start_scan_task(repo, task.scan_id)

        try:
            result = await _run_scan(task.scan_id, request, executable, unavailable_results)
        except Exception:
            logger.exception("Sync scan %s failed unexpectedly", task.scan_id)
            await fail_scan_task(repo, task.scan_id, "INTERNAL_ERROR")
            raise ApiError("INTERNAL_ERROR", "Scan execution failed")

        if result.status == ScanStatus.FAILED:
            await fail_scan_task(repo, task.scan_id, "All engines failed", result)
        else:
            await complete_scan_task(repo, task.scan_id, result, result.status)

        return result.model_dump()
