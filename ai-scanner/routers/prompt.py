"""Prompt 扫描路由。"""
import asyncio
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, UploadFile

from models import (
    PromptScanRequest,
    ScanCategory,
    ScanResult,
    ScannerResult,
    SeverityLevel,
)

router = APIRouter(prefix="/api/scan", tags=["prompt"])


def _get_prompt_adapters(scanner_names: list[str] | None = None):
    """获取可用的 Prompt 类适配器。"""
    from main import get_adapters
    adapters = [
        a for a in get_adapters()
        if a.is_available() and ScanCategory.PROMPT in a.categories
    ]
    if scanner_names:
        adapters = [a for a in adapters if a.name in scanner_names]
    return adapters


def _aggregate_results(
    scanner_results: list[ScannerResult],
    target: str,
) -> ScanResult:
    """聚合多个扫描器的结果为统一 ScanResult。"""
    overall_safe = all(r.is_safe for r in scanner_results)

    # 统计各严重等级
    severity_order = list(SeverityLevel)
    severity_counts: dict[str, int] = {}
    max_severity = SeverityLevel.SAFE
    for r in scanner_results:
        for f in r.findings:
            severity_counts[f.severity.value] = severity_counts.get(f.severity.value, 0) + 1
            if severity_order.index(f.severity) < severity_order.index(max_severity):
                max_severity = f.severity

    total_findings = sum(len(r.findings) for r in scanner_results)

    now = datetime.now(timezone.utc).isoformat()
    return ScanResult(
        scan_id=str(uuid.uuid4()),
        scan_category=ScanCategory.PROMPT,
        target=target[:200] + ("..." if len(target) > 200 else ""),
        overall_safe=overall_safe,
        overall_severity=max_severity,
        scanner_results=scanner_results,
        total_findings=total_findings,
        severity_counts=severity_counts,
        created_at=now,
        finished_at=now,
    )


@router.post("/prompt", summary="扫描 Prompt 文本")
async def scan_prompt(req: PromptScanRequest) -> ScanResult:
    if not req.text.strip():
        raise HTTPException(400, "文本内容不能为空")
    if len(req.text) > 200_000:
        raise HTTPException(413, "文本过长（上限 200,000 字符）")

    adapters = _get_prompt_adapters(req.scanners)
    if not adapters:
        raise HTTPException(503, "没有可用的 Prompt 扫描器")

    # 并行执行所有适配器
    tasks = []
    for adapter in adapters:
        kwargs = {"text": req.text}
        if adapter.name == "llm_guard" and req.llm_guard_scanners:
            kwargs["scanner_names"] = req.llm_guard_scanners
        if adapter.name == "nova" and not req.use_llm_evaluation:
            continue  # Nova 需要 LLM，未启用则跳过
        tasks.append(adapter.scan(**kwargs))

    if not tasks:
        raise HTTPException(503, "没有可用的 Prompt 扫描器")

    results = await asyncio.gather(*tasks, return_exceptions=True)

    scanner_results = []
    for r in results:
        if isinstance(r, Exception):
            scanner_results.append(ScannerResult(
                scanner_name="unknown",
                is_safe=True,
                findings=[],
                duration_ms=0,
                error=str(r),
            ))
        else:
            scanner_results.append(r)

    return _aggregate_results(scanner_results, req.text)


@router.post("/prompt/file", summary="上传文件扫描 Prompt")
async def scan_prompt_file(
    file: UploadFile = File(..., description="Prompt 文本文件 (.txt / .md)"),
    scanners: str | None = None,
) -> ScanResult:
    data = await file.read()
    text = data.decode("utf-8", errors="replace")

    scanner_list = scanners.split(",") if scanners else None
    req = PromptScanRequest(text=text, scanners=scanner_list)
    return await scan_prompt(req)
