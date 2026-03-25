"""Skills 扫描路由。"""
import asyncio
import os
import shutil
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from models import (
    ScanCategory,
    ScanResult,
    ScannerResult,
    SeverityLevel,
    TaskResponse,
)
from task_store import store
import config

router = APIRouter(prefix="/api/scan", tags=["skills"])


def _get_skills_adapters(scanner_names: list[str] | None = None):
    from main import get_adapters
    adapters = [
        a for a in get_adapters()
        if a.is_available() and ScanCategory.SKILLS in a.categories
    ]
    if scanner_names:
        adapters = [a for a in adapters if a.name in scanner_names]
    return adapters


def _aggregate(scanner_results: list[ScannerResult], target: str) -> ScanResult:
    overall_safe = all(r.is_safe for r in scanner_results)
    severity_order = list(SeverityLevel)
    severity_counts: dict[str, int] = {}
    max_severity = SeverityLevel.SAFE
    for r in scanner_results:
        for f in r.findings:
            severity_counts[f.severity.value] = severity_counts.get(f.severity.value, 0) + 1
            if severity_order.index(f.severity) < severity_order.index(max_severity):
                max_severity = f.severity
    now = datetime.now(timezone.utc).isoformat()
    return ScanResult(
        scan_id=str(uuid.uuid4()),
        scan_category=ScanCategory.SKILLS,
        target=target,
        overall_safe=overall_safe,
        overall_severity=max_severity,
        scanner_results=scanner_results,
        total_findings=sum(len(r.findings) for r in scanner_results),
        severity_counts=severity_counts,
        created_at=now,
        finished_at=now,
    )


async def _run_skills_scan(task_id: str, file_bytes: bytes, filename: str, scanner_names: list[str] | None, use_llm: bool):
    store.mark_running(task_id)
    tmp_dir = None
    try:
        # 解压 ZIP 到临时目录
        tmp_dir = tempfile.mkdtemp(prefix="ai_scanner_skills_")
        zip_path = os.path.join(tmp_dir, filename)
        with open(zip_path, "wb") as f:
            f.write(file_bytes)

        extract_dir = os.path.join(tmp_dir, "extracted")
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        adapters = _get_skills_adapters(scanner_names)
        if not adapters:
            store.mark_failed(task_id, "没有可用的 Skills 扫描器")
            return

        tasks = []
        for adapter in adapters:
            kwargs = {"path": extract_dir, "scan_type": "skills"}
            if adapter.name == "cisco_skill":
                kwargs = {"path": extract_dir, "use_llm": use_llm}
            elif adapter.name == "nova":
                kwargs = {"scan_type": "skills", "path": extract_dir, "recursive": True}
            tasks.append(adapter.scan(**kwargs))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        scanner_results = []
        for r in results:
            if isinstance(r, Exception):
                scanner_results.append(ScannerResult(
                    scanner_name="unknown", is_safe=True, findings=[], error=str(r),
                ))
            else:
                scanner_results.append(r)

        scan_result = _aggregate(scanner_results, filename)
        store.mark_completed(task_id, scan_result)

    except Exception as e:
        store.mark_failed(task_id, str(e))
    finally:
        if tmp_dir and os.path.exists(tmp_dir):
            shutil.rmtree(tmp_dir, ignore_errors=True)


@router.post("/skills", summary="上传 Skills ZIP 包扫描")
async def scan_skills(
    file: UploadFile = File(..., description="Skills ZIP 压缩包"),
    scanners: str | None = Form(None, description="指定扫描器，逗号分隔"),
    use_llm: bool = Form(False),
) -> TaskResponse:
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "请上传 .zip 格式文件")
    if file.size and file.size > config.MAX_UPLOAD_SIZE:
        raise HTTPException(413, "文件过大")

    data = await file.read()
    scanner_list = scanners.split(",") if scanners else None
    task = store.create(ScanCategory.SKILLS, file.filename or "skills.zip")
    asyncio.create_task(
        _run_skills_scan(task.task_id, data, file.filename or "skills.zip", scanner_list, use_llm)
    )
    return TaskResponse(task_id=task.task_id, status=task.status, message="任务已提交")
