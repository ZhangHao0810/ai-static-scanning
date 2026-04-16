"""v1 MCP 扫描路由 (Phase 1.5 / 1.6)。

POST /v1/scans/mcp — 异步 MCP Remote 扫描，接入 mcp_scanner / nova。

引擎名映射：
  对外 v1 名        内部适配器名
  mcp_scanner  ->  cisco_mcp
  nova         ->  nova
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import config as _config
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from api_errors import ApiError, url_error_to_api_error
from auth import require_api_key
from models import ScannerResult
from models_v1 import (
    EngineName,
    EngineResult,
    EngineStatus,
    FindingEvidence,
    FindingLocation,
    MCPRemoteAuthRequest,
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
from url_security import URLSecurityError, check_url

logger = logging.getLogger(__name__)

router = APIRouter(tags=["v1-mcp"])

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
_MCP_ENGINE_TO_ADAPTER: dict[EngineName, str] = {
    EngineName.MCP_SCANNER: "cisco_mcp",
    EngineName.NOVA: "nova",
}
_MCP_ENGINES: set[EngineName] = set(_MCP_ENGINE_TO_ADAPTER.keys())

# mcp_scanner 在 engine_options 中允许透传的参数
_MCP_SCANNER_ALLOWED_OPTIONS = {"analyzers", "scan_tools", "scan_prompts", "scan_resources"}


# ── severity 映射 ────────────────────────────────────

_SEVERITY_MAP: dict[str, SeverityLevel] = {
    "critical": SeverityLevel.CRITICAL,
    "high": SeverityLevel.HIGH,
    "medium": SeverityLevel.MEDIUM,
    "low": SeverityLevel.LOW,
    "info": SeverityLevel.INFO,
    "safe": SeverityLevel.INFO,
}


# ── legacy -> v1 转换 ────────────────────────────────


def _summarize_inventory(raw_result: dict[str, Any]) -> dict[str, Any]:
    """从底层 MCP 扫描结果提取轻量 inventory 摘要。"""
    tools = raw_result.get("tools") or []
    prompts = raw_result.get("prompts") or []
    resources = raw_result.get("resources") or []
    endpoints = raw_result.get("endpoints") or []
    transport_types = raw_result.get("transport_types") or []

    return {
        "transport_types": transport_types,
        "endpoint_count": len(endpoints),
        "tool_count": len(tools),
        "prompt_count": len(prompts),
        "resource_count": len(resources),
        "tool_names": [
            item.get("name")
            for item in tools
            if isinstance(item, dict) and item.get("name")
        ][:10],
        "prompt_names": [
            item.get("name")
            for item in prompts
            if isinstance(item, dict) and item.get("name")
        ][:10],
        "resource_uris": [
            item.get("uri")
            for item in resources
            if isinstance(item, dict) and item.get("uri")
        ][:10],
    }


def _build_engine_metadata(legacy_result: ScannerResult) -> dict[str, Any] | None:
    """从 legacy ScannerResult 提取 v1 EngineResult metadata。"""
    if not legacy_result.metadata:
        return None

    metadata = dict(legacy_result.metadata)
    raw_result = metadata.get("raw_result")
    if isinstance(raw_result, dict):
        metadata["inventory"] = _summarize_inventory(raw_result)
    return metadata or None


def convert_scanner_result(
    engine_name: str,
    legacy_result: ScannerResult,
) -> tuple[list[UnifiedFinding], EngineResult]:
    """将 legacy ScannerResult 转为 v1 UnifiedFinding 列表 + EngineResult。

    engine_name 使用 v1 对外名（如 mcp_scanner），而非内部适配器名（cisco_mcp）。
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
        metadata=_build_engine_metadata(legacy_result),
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
    server_url: str,
    engine_options: dict[str, Any] | None,
    remote_auth: MCPRemoteAuthRequest | None = None,
) -> dict[str, Any]:
    """为各引擎构造调用参数。

    remote_auth 只透传给 mcp_scanner；nova 保持原有调用方式不变。
    """
    if engine == EngineName.MCP_SCANNER:
        opts = (engine_options or {}).get("mcp_scanner", {})
        kwargs: dict[str, Any] = {"server_url": server_url}
        for key in _MCP_SCANNER_ALLOWED_OPTIONS:
            if key in opts:
                kwargs[key] = opts[key]
        if remote_auth is not None:
            kwargs["remote_auth"] = remote_auth
        return kwargs
    elif engine == EngineName.NOVA:
        return {"scan_type": "mcp", "target": server_url}
    return {"server_url": server_url}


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
        # 默认按固定顺序选所有 MCP 引擎，优先 mcp_scanner
        candidates = [EngineName.MCP_SCANNER, EngineName.NOVA]

    executable: list[EngineName] = []
    unavailable_results: list[EngineResult] = []

    for eng in candidates:
        adapter_name = _MCP_ENGINE_TO_ADAPTER[eng]
        adapter = _get_adapter_fn(adapter_name) if _get_adapter_fn else None
        if adapter is not None and adapter.is_available():
            executable.append(eng)
        elif requested is not None:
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
    server_url: str,
    executable_engines: list[EngineName],
    unavailable_engine_results: list[EngineResult],
    engine_options: dict[str, Any] | None,
    include_raw_results: bool,
    timeout: float,
    remote_auth: MCPRemoteAuthRequest | None = None,
) -> ScanResult:
    """执行引擎扫描、转换、聚合，返回 ScanResult。"""
    tasks = []
    for eng in executable_engines:
        adapter_name = _MCP_ENGINE_TO_ADAPTER[eng]
        adapter = _get_adapter_fn(adapter_name)
        call_kwargs = _build_call_kwargs(eng, server_url, engine_options, remote_auth)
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
        scan_type=ScanType.MCP,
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
    server_url: str,
    executable_engines: list[EngineName],
    unavailable_engine_results: list[EngineResult],
    engine_options: dict[str, Any] | None,
    include_raw_results: bool,
    timeout: float,
    remote_auth: MCPRemoteAuthRequest | None = None,
) -> None:
    """异步模式的后台扫描任务，带顶层 try/except 兜底。"""
    repo = _get_repo()
    try:
        await start_scan_task(repo, scan_id)

        result = await _run_scan(
            scan_id,
            server_url,
            executable_engines,
            unavailable_engine_results,
            engine_options,
            include_raw_results,
            timeout,
            remote_auth,
        )

        if result.status == ScanStatus.FAILED:
            await fail_scan_task(repo, scan_id, "All engines failed", result)
        else:
            await complete_scan_task(repo, scan_id, result, result.status)

    except Exception:
        logger.exception("Background MCP scan %s failed unexpectedly", scan_id)
        try:
            await fail_scan_task(repo, scan_id, "INTERNAL_ERROR")
        except Exception:
            logger.exception("Failed to mark task %s as failed", scan_id)


# ── 路由 ─────────────────────────────────────────────


@router.post("/v1/scans/mcp", dependencies=[Depends(require_api_key)])
async def scan_mcp(request: Request):
    """POST /v1/scans/mcp — 异步 MCP Remote 扫描。

    1.5 只支持 target_mode=remote、只支持异步模式。
    URL 安全检查：非法 URL / 私网 / SSRF 均被拦截。
    """
    # ── 解析 JSON 请求体 ──
    try:
        body = await request.json()
    except Exception:
        raise ApiError("INVALID_REQUEST_BODY", "Request body must be valid JSON")

    if not isinstance(body, dict):
        raise ApiError("INVALID_REQUEST_BODY", "Request body must be a JSON object")

    # ── target_mode 校验 ──
    target_mode = body.get("target_mode")
    if target_mode is None:
        raise ApiError("MISSING_REQUIRED_FIELD", "Field 'target_mode' is required")
    if target_mode != "remote":
        raise ApiError(
            "UNSUPPORTED_TARGET_MODE",
            f"Target mode '{target_mode}' is not supported. Only 'remote' is supported in v1.",
        )

    # ── server_url 校验 ──
    server_url = body.get("server_url")
    if not server_url or not isinstance(server_url, str) or not server_url.strip():
        raise ApiError("MISSING_REQUIRED_FIELD", "Field 'server_url' is required for remote mode")
    server_url = server_url.strip()

    # ── async 校验（1.5 只支持异步） ──
    async_value = body.get("async")
    if async_value is not None:
        if isinstance(async_value, bool):
            if not async_value:
                raise ApiError(
                    "INVALID_FIELD_VALUE",
                    "Synchronous mode is not supported for MCP scanning in v1; omit 'async' or set to true",
                )
        elif isinstance(async_value, str):
            normalized = async_value.strip().lower()
            if normalized in ("false", "0", "no"):
                raise ApiError(
                    "INVALID_FIELD_VALUE",
                    "Synchronous mode is not supported for MCP scanning in v1; omit 'async' or set to true",
                )
            elif normalized not in ("true", "1", "yes"):
                raise ApiError(
                    "INVALID_FIELD_VALUE",
                    f"Invalid value for 'async': {async_value!r}. Expected true or false.",
                )
        else:
            raise ApiError(
                "INVALID_FIELD_VALUE",
                f"Invalid value for 'async': {async_value!r}. Expected true or false.",
            )

    # ── engines 解析与校验 ──
    raw_engines = body.get("engines")
    requested_engines: list[EngineName] | None = None
    if raw_engines is not None:
        if not isinstance(raw_engines, list):
            raise ApiError("INVALID_FIELD_VALUE", "Field 'engines' must be a list")
        requested_engines = []
        for name in raw_engines:
            if not isinstance(name, str):
                raise ApiError("UNSUPPORTED_ENGINE", f"Unknown engine: {name!r}")
            try:
                eng = EngineName(name)
            except ValueError:
                raise ApiError("UNSUPPORTED_ENGINE", f"Unknown engine: '{name}'")
            if eng not in _MCP_ENGINES:
                raise ApiError(
                    "UNSUPPORTED_ENGINE",
                    f"Engine '{name}' is not supported for MCP scanning",
                )
            requested_engines.append(eng)

    # ── engine_options 校验 ──
    raw_engine_options = body.get("engine_options")
    parsed_engine_options: dict[str, Any] | None = None
    if raw_engine_options is not None:
        if not isinstance(raw_engine_options, dict):
            raise ApiError("INVALID_FIELD_VALUE", "engine_options must be a valid JSON object")
        parsed_engine_options = raw_engine_options

    # ── include_raw_results 严格 bool 校验 ──
    raw_include = body.get("include_raw_results", False)
    if not isinstance(raw_include, bool):
        raise ApiError("INVALID_FIELD_VALUE", "Field 'include_raw_results' must be a boolean")
    include_raw_results: bool = raw_include

    # ── remote_auth 解析与校验 ──
    raw_auth = body.get("remote_auth")
    remote_auth_obj: MCPRemoteAuthRequest | None = None
    if raw_auth is not None:
        if not isinstance(raw_auth, dict):
            raise ApiError("INVALID_FIELD_VALUE", "Field 'remote_auth' must be a JSON object")
        auth_type = raw_auth.get("auth_type", "none")
        if auth_type not in ("none", "bearer", "apikey"):
            raise ApiError(
                "INVALID_FIELD_VALUE",
                f"remote_auth.auth_type must be 'none', 'bearer', or 'apikey', got {auth_type!r}",
            )
        if auth_type == "bearer":
            bearer_token = raw_auth.get("bearer_token")
            if not bearer_token or not isinstance(bearer_token, str) or not bearer_token.strip():
                raise ApiError(
                    "MISSING_REQUIRED_FIELD",
                    "remote_auth.bearer_token is required when auth_type is 'bearer'",
                )
        if auth_type == "apikey":
            api_key = raw_auth.get("api_key")
            api_key_header = raw_auth.get("api_key_header")
            if not api_key or not isinstance(api_key, str) or not api_key.strip():
                raise ApiError(
                    "MISSING_REQUIRED_FIELD",
                    "remote_auth.api_key is required when auth_type is 'apikey'",
                )
            if not api_key_header or not isinstance(api_key_header, str) or not api_key_header.strip():
                raise ApiError(
                    "MISSING_REQUIRED_FIELD",
                    "remote_auth.api_key_header is required when auth_type is 'apikey'",
                )
        custom_headers = raw_auth.get("custom_headers")
        if custom_headers is not None:
            if not isinstance(custom_headers, dict):
                raise ApiError(
                    "INVALID_FIELD_VALUE",
                    "remote_auth.custom_headers must be a JSON object",
                )
            # 确定受保护的头名集合（大小写不敏感比较）
            protected_headers: set[str] = {"authorization"}
            if auth_type == "apikey":
                _akh = raw_auth.get("api_key_header")
                if _akh and isinstance(_akh, str) and _akh.strip():
                    protected_headers.add(_akh.strip().lower())
            for k, v in custom_headers.items():
                if not isinstance(k, str) or not k.strip():
                    raise ApiError(
                        "INVALID_FIELD_VALUE",
                        "remote_auth.custom_headers keys must be non-empty strings",
                    )
                if not isinstance(v, str) or not v.strip():
                    raise ApiError(
                        "INVALID_FIELD_VALUE",
                        "remote_auth.custom_headers values must be non-empty strings",
                    )
                if k.strip().lower() in protected_headers:
                    raise ApiError(
                        "INVALID_FIELD_VALUE",
                        f"remote_auth.custom_headers must not override protected header '{k.strip()}'",
                    )
        remote_auth_obj = MCPRemoteAuthRequest(
            auth_type=auth_type,
            bearer_token=raw_auth.get("bearer_token"),
            api_key=raw_auth.get("api_key"),
            api_key_header=raw_auth.get("api_key_header"),
            custom_headers=custom_headers,
        )

    # ── URL 安全检查 ──
    try:
        server_url = check_url(server_url)
    except URLSecurityError as exc:
        raise url_error_to_api_error(exc)

    # ── 引擎选择 ──
    executable, unavailable_results = _select_engines(requested_engines)

    if not executable and not unavailable_results:
        raise ApiError("ENGINE_UNAVAILABLE", "No available engines for MCP scanning")

    if not executable:
        raise ApiError("ENGINE_UNAVAILABLE", "All requested engines are unavailable")

    timeout = float(_config.SCAN_TIMEOUT)

    # ── request_meta（脱敏：不写入 bearer_token / api_key / custom_headers 值）──
    has_remote_auth = (
        remote_auth_obj is not None and remote_auth_obj.auth_type != "none"
    )
    request_meta: dict[str, Any] = {
        "engines": [e.value for e in executable] + [er.engine for er in unavailable_results],
        "server_url": server_url,
        "target_mode": "remote",
        "async": True,
        "include_raw_results": include_raw_results,
        "requested_engines_explicit": requested_engines is not None,
        "has_remote_auth": has_remote_auth,
        "remote_auth_type": remote_auth_obj.auth_type if remote_auth_obj else "none",
    }
    if remote_auth_obj and remote_auth_obj.custom_headers:
        request_meta["custom_header_names"] = list(remote_auth_obj.custom_headers.keys())

    repo = _get_repo()
    task = await create_scan_task(repo, ScanType.MCP, request_meta)

    asyncio.create_task(
        _background_scan(
            task.scan_id,
            server_url,
            executable,
            unavailable_results,
            parsed_engine_options,
            include_raw_results,
            timeout,
            remote_auth_obj,
        )
    )

    return JSONResponse(
        status_code=202,
        content=TaskResponse(
            scan_id=task.scan_id,
            scan_type=ScanType.MCP,
            status=ScanStatus.QUEUED,
            message="Scan task created, use GET /v1/scans/{scan_id} to check status",
        ).model_dump(),
    )
