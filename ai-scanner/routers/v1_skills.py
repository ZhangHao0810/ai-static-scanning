"""v1 Skills 扫描路由 (Phase 1.4 / 1.6)。

POST /v1/scans/skills — 异步 Skills ZIP 扫描，接入 skill_scanner / nova。

引擎名映射：
  对外 v1 名          内部适配器名
  skill_scanner  ->  cisco_skill
  nova           ->  nova
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Annotated, Any, Optional

import config as _config
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse

from api_errors import ApiError, zip_error_to_api_error
from auth import require_api_key
from models import ScannerResult
from models_v1 import (
    EngineName,
    EngineResult,
    EngineStatus,
    FindingEvidence,
    FindingLocation,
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
from zip_security import ZipSecurityError, SafeExtractResult, check_zip, cleanup, validate_and_extract

logger = logging.getLogger(__name__)

router = APIRouter(tags=["v1-skills"])

# ── 依赖注入 ─────────────────────────────────────────

_repo: ScanTaskRepository | None = None
_get_adapter_fn = None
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

# v1 对外引擎名 -> 内部适配器名
_SKILLS_ENGINE_TO_ADAPTER: dict[EngineName, str] = {
    EngineName.SKILL_SCANNER: "cisco_skill",
    EngineName.NOVA: "nova",
}
_SKILLS_ENGINES: set[EngineName] = set(_SKILLS_ENGINE_TO_ADAPTER.keys())


# ── severity 映射 ────────────────────────────────────

# legacy SeverityLevel.SAFE 在 v1 中不存在，映射为 INFO
_SEVERITY_MAP: dict[str, SeverityLevel] = {
    "critical": SeverityLevel.CRITICAL,
    "high": SeverityLevel.HIGH,
    "medium": SeverityLevel.MEDIUM,
    "low": SeverityLevel.LOW,
    "info": SeverityLevel.INFO,
    "safe": SeverityLevel.INFO,
}


# ── legacy -> v1 转换 ────────────────────────────────


def convert_scanner_result(
    engine_name: str,
    legacy_result: ScannerResult,
) -> tuple[list[UnifiedFinding], EngineResult]:
    """将 legacy ScannerResult 转为 v1 UnifiedFinding 列表 + EngineResult。

    engine_name 使用 v1 对外名（如 skill_scanner），而非内部适配器名（cisco_skill）。
    """
    if legacy_result.error is not None:
        status = EngineStatus.FAILED
    else:
        status = EngineStatus.COMPLETED

    findings: list[UnifiedFinding] = []
    for lf in legacy_result.findings:
        severity = _SEVERITY_MAP.get(lf.severity.value, SeverityLevel.INFO)

        location = None
        if lf.file_path or lf.line_number:
            location = FindingLocation(
                file_path=lf.file_path,
                line_number=lf.line_number,
            )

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
    engine: EngineName,
    extract_dir: str,
    engine_options: dict[str, Any] | None,
) -> dict[str, Any]:
    """为各引擎构造调用参数。"""
    if engine == EngineName.SKILL_SCANNER:
        opts = (engine_options or {}).get("skill_scanner", {})
        use_llm = bool(opts.get("use_llm", False))
        return {"path": extract_dir, "use_llm": use_llm}
    elif engine == EngineName.NOVA:
        opts = (engine_options or {}).get("nova", {})
        recursive = bool(opts.get("recursive", True))
        return {"scan_type": "skills", "path": extract_dir, "recursive": recursive}
    return {"path": extract_dir}


# ── Skill 根目录解析 ─────────────────────────────────


def _resolve_skill_root(extract_dir: str) -> str:
    """解析 ZIP 内实际包含 SKILL.md 的 skill 根目录。

    规则：
    - 根目录直接存在 SKILL.md → 返回 extract_dir（保持原有行为）
    - 根目录无 SKILL.md → 递归查找所有 SKILL.md：
        - 恰好 1 个 → 返回其所在目录
        - 0 个 → raise ApiError(MISSING_REQUIRED_FIELD)
        - 多个 → raise ApiError(INVALID_FIELD_VALUE)，提示存在歧义
    """
    if os.path.isfile(os.path.join(extract_dir, "SKILL.md")):
        return extract_dir

    skill_md_dirs: list[str] = []
    for dirpath, _dirnames, filenames in os.walk(extract_dir):
        if "SKILL.md" in filenames:
            skill_md_dirs.append(dirpath)

    if len(skill_md_dirs) == 0:
        raise ApiError(
            "MISSING_REQUIRED_FIELD",
            "ZIP contains no SKILL.md file; cannot determine skill root directory",
        )

    if len(skill_md_dirs) > 1:
        candidates = ", ".join(
            os.path.relpath(p, extract_dir) for p in sorted(skill_md_dirs)
        )
        raise ApiError(
            "INVALID_FIELD_VALUE",
            f"ZIP contains {len(skill_md_dirs)} SKILL.md files ({candidates}); "
            "ambiguous skill root — package exactly one skill per ZIP",
        )

    resolved = skill_md_dirs[0]
    return resolved


# ── 引擎选择 ─────────────────────────────────────────


def _select_engines(
    requested: list[EngineName] | None,
) -> tuple[list[EngineName], list[EngineResult]]:
    """返回 (可执行引擎列表, 不可用引擎的 synthetic EngineResult 列表)。

    调用前需确保 requested 中的所有引擎已通过合法性校验（在路由层完成）。
    去重保留原顺序。
    """
    if requested is not None:
        seen: set[EngineName] = set()
        candidates: list[EngineName] = []
        for eng in requested:
            if eng not in seen:
                seen.add(eng)
                candidates.append(eng)
    else:
        # 默认按固定顺序选所有 Skills 引擎
        candidates = [EngineName.SKILL_SCANNER, EngineName.NOVA]

    executable: list[EngineName] = []
    unavailable_results: list[EngineResult] = []

    for eng in candidates:
        adapter_name = _SKILLS_ENGINE_TO_ADAPTER[eng]
        adapter = _get_adapter_fn(adapter_name) if _get_adapter_fn else None
        if adapter is not None and adapter.is_available():
            executable.append(eng)
        elif requested is not None:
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

    return executable, unavailable_results


# ── 核心扫描流程 ─────────────────────────────────────


async def _run_scan(
    scan_id: str,
    extract_dir: str,
    executable_engines: list[EngineName],
    unavailable_engine_results: list[EngineResult],
    engine_options: dict[str, Any] | None,
    include_raw_results: bool,
    timeout: float,
) -> ScanResult:
    """执行引擎扫描、转换、聚合，返回 ScanResult。"""
    tasks = []
    for eng in executable_engines:
        adapter_name = _SKILLS_ENGINE_TO_ADAPTER[eng]
        adapter = _get_adapter_fn(adapter_name)
        call_kwargs = _build_call_kwargs(eng, extract_dir, engine_options)
        tasks.append(_execute_one_engine(eng.value, adapter, call_kwargs, timeout))

    legacy_results: list[ScannerResult] = await asyncio.gather(*tasks)

    all_findings: list[UnifiedFinding] = []
    all_engine_results: list[EngineResult] = list(unavailable_engine_results)
    raw_results: dict[str, Any] = {}

    for eng, legacy_res in zip(executable_engines, legacy_results):
        findings, engine_result = convert_scanner_result(eng.value, legacy_res)
        all_findings.extend(findings)
        all_engine_results.append(engine_result)
        if include_raw_results:
            raw_results[eng.value] = legacy_res.model_dump()

    summary = ScanSummary.compute(all_findings, all_engine_results)

    _STATUS_MAP = {
        ResultSemantics.NO_FINDINGS: ScanStatus.COMPLETED,
        ResultSemantics.FINDINGS_DETECTED: ScanStatus.COMPLETED,
        ResultSemantics.PARTIAL_SUCCESS: ScanStatus.PARTIAL_SUCCESS,
        ResultSemantics.SCAN_FAILED: ScanStatus.FAILED,
    }
    scan_status = _STATUS_MAP[summary.result_semantics]

    result = ScanResult(
        scan_id=scan_id,
        scan_type=ScanType.SKILLS,
        status=scan_status,
        summary=summary,
        findings=all_findings,
        engine_results=all_engine_results,
        raw_results=raw_results if include_raw_results else None,
        warnings=[],
    )

    # 翻译响应（如果启用）
    if _response_translator is not None:
        try:
            result = await _response_translator.translate(result)
        except Exception:
            logger.exception("Response translation failed, returning original result")

    return result


# ── 异步后台任务 ─────────────────────────────────────


async def _background_scan(
    scan_id: str,
    zip_bytes: bytes,
    executable_engines: list[EngineName],
    unavailable_engine_results: list[EngineResult],
    engine_options: dict[str, Any] | None,
    include_raw_results: bool,
    timeout: float,
) -> None:
    """异步模式的后台扫描任务，带顶层 try/except 兜底。"""
    repo = _get_repo()
    extract_result: SafeExtractResult | None = None
    try:
        await start_scan_task(repo, scan_id)

        # ZIP 安全解压
        try:
            extract_result = validate_and_extract(zip_bytes)
        except ZipSecurityError as exc:
            api_err = zip_error_to_api_error(exc)
            await fail_scan_task(repo, scan_id, api_err.code)
            return

        # 解析实际 skill 根目录（支持单层/多层包装目录）
        try:
            skill_root = _resolve_skill_root(extract_result.extract_dir)
        except ApiError as exc:
            logger.warning("Skills scan %s: skill root resolution failed: %s", scan_id, exc.message)
            await fail_scan_task(repo, scan_id, exc.message)
            return
        if skill_root != extract_result.extract_dir:
            logger.info(
                "Skills scan %s: using skill root %r (wrapped inside extract_dir)",
                scan_id,
                os.path.relpath(skill_root, extract_result.extract_dir),
            )

        result = await _run_scan(
            scan_id,
            skill_root,
            executable_engines,
            unavailable_engine_results,
            engine_options,
            include_raw_results,
            timeout,
        )

        if result.status == ScanStatus.FAILED:
            await fail_scan_task(repo, scan_id, "All engines failed", result)
        else:
            await complete_scan_task(repo, scan_id, result, result.status)

    except Exception:
        logger.exception("Background skills scan %s failed unexpectedly", scan_id)
        try:
            await fail_scan_task(repo, scan_id, "INTERNAL_ERROR")
        except Exception:
            logger.exception("Failed to mark task %s as failed", scan_id)
    finally:
        if extract_result is not None:
            cleanup(extract_result)


# ── 路由 ─────────────────────────────────────────────


@router.post("/v1/scans/skills", dependencies=[Depends(require_api_key)])
async def scan_skills(
    file: UploadFile = File(..., description="Skills ZIP 压缩包"),
    async_mode: Annotated[Optional[str], Form(alias="async")] = None,
    engines: Optional[str] = Form(
        default=None,
        description="引擎列表，逗号分隔，支持 skill_scanner / nova",
    ),
    engine_options: Optional[str] = Form(
        default=None,
        description="引擎参数，JSON 字符串",
    ),
    include_raw_results: bool = Form(default=False),
):
    """POST /v1/scans/skills — 异步 Skills ZIP 扫描。

    表单字段 `async`（缺省 true）：1.4 只支持异步模式；
    传 false/0/no 或其他不可识别值均返回 400 INVALID_FIELD_VALUE。
    """

    # ── async 模式校验（1.4 只支持异步）──
    _TRUE_VALUES = {"true", "1", "yes"}
    _FALSE_VALUES = {"false", "0", "no"}
    if async_mode is not None:
        normalized = async_mode.strip().lower()
        if normalized in _FALSE_VALUES:
            raise ApiError(
                "INVALID_FIELD_VALUE",
                "Synchronous mode is not supported for skills scanning in v1; omit 'async' or set to 'true'",
            )
        elif normalized not in _TRUE_VALUES:
            raise ApiError(
                "INVALID_FIELD_VALUE",
                f"Invalid value for 'async': {async_mode!r}. Expected 'true' or 'false'.",
            )

    # ── 文件扩展名校验 ──
    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".zip"):
        raise ApiError("UNSUPPORTED_FILE_TYPE", "Only .zip files are supported")

    # ── 读取文件并检查上传大小 ──
    file_bytes = await file.read()
    if len(file_bytes) > _config.MAX_UPLOAD_SIZE:
        raise ApiError(
            "UPLOAD_TOO_LARGE",
            f"File size exceeds maximum of {_config.MAX_UPLOAD_SIZE} bytes",
        )

    # ── ZIP 同步安全校验（路径穿越、entry 数量、解压大小、合法性） ──
    try:
        check_zip(file_bytes)
    except ZipSecurityError as exc:
        raise zip_error_to_api_error(exc)

    # ── 引擎解析与合法性校验 ──
    requested_engines: list[EngineName] | None = None
    if engines:
        raw_names = [e.strip() for e in engines.split(",") if e.strip()]
        requested_engines = []
        for name in raw_names:
            try:
                eng = EngineName(name)
            except ValueError:
                raise ApiError("UNSUPPORTED_ENGINE", f"Unknown engine: '{name}'")
            if eng not in _SKILLS_ENGINES:
                raise ApiError(
                    "UNSUPPORTED_ENGINE",
                    f"Engine '{name}' is not supported for skills scanning",
                )
            requested_engines.append(eng)

    # ── 引擎选择 ──
    executable, unavailable_results = _select_engines(requested_engines)

    if not executable and not unavailable_results:
        raise ApiError("ENGINE_UNAVAILABLE", "No available engines for skills scanning")

    if not executable:
        raise ApiError("ENGINE_UNAVAILABLE", "All requested engines are unavailable")

    # ── engine_options 解析 ──
    parsed_engine_options: dict[str, Any] | None = None
    if engine_options:
        try:
            parsed = json.loads(engine_options)
        except Exception:
            raise ApiError("INVALID_FIELD_VALUE", "engine_options must be a valid JSON object")
        if not isinstance(parsed, dict):
            raise ApiError("INVALID_FIELD_VALUE", "engine_options must be a valid JSON object")
        parsed_engine_options = parsed

    timeout = float(_config.SCAN_TIMEOUT)

    # ── request_meta（不存原始文件字节） ──
    request_meta = {
        "engines": [e.value for e in executable] + [er.engine for er in unavailable_results],
        "filename": filename,
        "async": True,
        "include_raw_results": include_raw_results,
        "requested_engines_explicit": requested_engines is not None,
    }

    repo = _get_repo()
    task = await create_scan_task(repo, ScanType.SKILLS, request_meta)

    asyncio.create_task(
        _background_scan(
            task.scan_id,
            file_bytes,
            executable,
            unavailable_results,
            parsed_engine_options,
            include_raw_results,
            timeout,
        )
    )

    return JSONResponse(
        status_code=202,
        content=TaskResponse(
            scan_id=task.scan_id,
            scan_type=ScanType.SKILLS,
            status=ScanStatus.QUEUED,
            message="Scan task created, use GET /v1/scans/{scan_id} to check status",
        ).model_dump(),
    )
