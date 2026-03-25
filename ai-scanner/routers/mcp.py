"""MCP 扫描路由。"""
import asyncio
import os
import shutil
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from models import (
    MCPRemoteScanRequest,
    ScanCategory,
    ScanResult,
    ScannerResult,
    SeverityLevel,
    TaskResponse,
)
from task_store import store
import config

router = APIRouter(prefix="/api/scan", tags=["mcp"])


def _get_mcp_adapters(scanner_names: list[str] | None = None):
    from main import get_adapters
    adapters = [
        a for a in get_adapters()
        if a.is_available() and ScanCategory.MCP in a.categories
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
        scan_category=ScanCategory.MCP,
        target=target,
        overall_safe=overall_safe,
        overall_severity=max_severity,
        scanner_results=scanner_results,
        total_findings=sum(len(r.findings) for r in scanner_results),
        severity_counts=severity_counts,
        created_at=now,
        finished_at=now,
    )


async def _run_mcp_remote_scan(task_id: str, req: MCPRemoteScanRequest):
    store.mark_running(task_id)
    try:
        adapters = _get_mcp_adapters(req.scanners)
        if not adapters:
            store.mark_failed(task_id, "没有可用的 MCP 扫描器")
            return

        tasks = []
        for adapter in adapters:
            if adapter.name == "cisco_mcp":
                tasks.append(adapter.scan(
                    server_url=req.server_url,
                    scan_tools=req.scan_tools,
                    scan_prompts=req.scan_prompts,
                    scan_resources=req.scan_resources,
                ))
            elif adapter.name == "nova":
                tasks.append(adapter.scan(
                    scan_type="mcp",
                    target=req.server_url,
                ))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        scanner_results = []
        for r in results:
            if isinstance(r, Exception):
                scanner_results.append(ScannerResult(
                    scanner_name="unknown", is_safe=True, findings=[], error=str(r),
                ))
            else:
                scanner_results.append(r)

        scan_result = _aggregate(scanner_results, req.server_url)
        store.mark_completed(task_id, scan_result)
    except Exception as e:
        store.mark_failed(task_id, str(e))


async def _run_mcp_package_scan(task_id: str, file_bytes: bytes, filename: str, scanner_names: list[str] | None):
    """扫描上传的 MCP ZIP 包（通过 Nova stdio 模式）。"""
    store.mark_running(task_id)
    tmp_dir = None
    try:
        tmp_dir = tempfile.mkdtemp(prefix="ai_scanner_mcp_")
        zip_path = os.path.join(tmp_dir, filename)
        with open(zip_path, "wb") as f:
            f.write(file_bytes)

        extract_dir = os.path.join(tmp_dir, "extracted")
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        # 自动检测 MCP 启动命令
        startup_cmd = _detect_mcp_startup(extract_dir)
        if not startup_cmd:
            store.mark_failed(task_id, "无法检测 MCP 启动命令（需要 server.py / main.py / package.json）")
            return

        adapters = _get_mcp_adapters(scanner_names)
        if not adapters:
            store.mark_failed(task_id, "没有可用的 MCP 扫描器")
            return

        # 使用 nova 的 stdio 扫描
        tasks = []
        for adapter in adapters:
            if adapter.name == "nova":
                tasks.append(adapter.scan(scan_type="mcp", target=startup_cmd))

        if not tasks:
            store.mark_failed(task_id, "MCP 包扫描仅支持 Nova 适配器")
            return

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


def _detect_mcp_startup(extract_dir: str) -> str | None:
    """自动检测 MCP 启动命令（复用 scan-web 的逻辑）。"""
    import json

    # 检查 package.json (Node.js)
    pkg_json = os.path.join(extract_dir, "package.json")
    if os.path.isfile(pkg_json):
        try:
            with open(pkg_json, "r", encoding="utf-8") as f:
                pkg = json.load(f)
            main = pkg.get("main", "index.js")
            return f"node {os.path.join(extract_dir, main)}"
        except Exception:
            pass

    # 检查 Python 入口
    for name in ("server.py", "main.py", "app.py"):
        entry = os.path.join(extract_dir, name)
        if os.path.isfile(entry):
            return f"python {entry}"

    # 检查 mcp.json
    mcp_json = os.path.join(extract_dir, "mcp.json")
    if os.path.isfile(mcp_json):
        try:
            with open(mcp_json, "r", encoding="utf-8") as f:
                data = json.load(f)
            cmd = data.get("command")
            if cmd:
                return cmd
        except Exception:
            pass

    return None


@router.post("/mcp/remote", summary="扫描远程 MCP Server")
async def scan_mcp_remote(req: MCPRemoteScanRequest) -> TaskResponse:
    task = store.create(ScanCategory.MCP, req.server_url)
    asyncio.create_task(_run_mcp_remote_scan(task.task_id, req))
    return TaskResponse(task_id=task.task_id, status=task.status, message="任务已提交")


@router.post("/mcp/package", summary="上传 MCP ZIP 包扫描")
async def scan_mcp_package(
    file: UploadFile = File(..., description="MCP ZIP 压缩包"),
    scanners: str | None = Form(None),
) -> TaskResponse:
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "请上传 .zip 格式文件")
    if file.size and file.size > config.MAX_UPLOAD_SIZE:
        raise HTTPException(413, "文件过大")

    data = await file.read()
    scanner_list = scanners.split(",") if scanners else None
    task = store.create(ScanCategory.MCP, file.filename or "mcp.zip")
    asyncio.create_task(
        _run_mcp_package_scan(task.task_id, data, file.filename or "mcp.zip", scanner_list)
    )
    return TaskResponse(task_id=task.task_id, status=task.status, message="任务已提交")
