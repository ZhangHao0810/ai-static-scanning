"""
Nova Proximity Web API
FastAPI backend exposing upload + scan endpoints.
"""
import asyncio
import uuid
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import config
import scanner
import prompt_scanner
from models import ScanTask, ScanType, TaskStatus

app = FastAPI(title="AI 安全静态扫描平台", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory task store (good enough for single-instance dev/demo)
_tasks: dict[str, ScanTask] = {}


def _new_task(scan_type: ScanType, filename: str) -> ScanTask:
    task = ScanTask(
        task_id=str(uuid.uuid4()),
        scan_type=scan_type,
        status=TaskStatus.pending,
        filename=filename,
        created_at=datetime.utcnow().isoformat(),
    )
    _tasks[task.task_id] = task
    return task


async def _run_task(task: ScanTask, file_bytes: bytes, use_llm: bool):
    task.status = TaskStatus.running
    result = await scanner.run_scan(
        file_bytes=file_bytes,
        original_filename=task.filename,
        scan_type=task.scan_type.value,
        use_llm=use_llm,
    )
    task.finished_at = datetime.utcnow().isoformat()
    if result.get("status") == "error":
        task.status = TaskStatus.failed
        task.error = result.get("error") or "Unknown error"
    else:
        task.status = TaskStatus.completed
    task.result = result


async def _run_prompt_task(task: ScanTask, text: str, use_llm: bool = False):
    """Prompt 扫描：正则规则匹配 + 可选 NOVA 语义分析。"""
    task.status = TaskStatus.running
    try:
        # scan_prompt 在有 LLM 时会发起网络请求，放到线程池避免阻塞事件循环
        report = await asyncio.to_thread(prompt_scanner.scan_prompt, text, use_llm)
        task.status = TaskStatus.completed
        task.result = {"scan_type": "prompt", "report": report}
    except Exception as e:
        task.status = TaskStatus.failed
        task.error = str(e)
    task.finished_at = datetime.utcnow().isoformat()


@app.post("/api/scan/prompt-text", summary="直接粘贴 Prompt 文本并扫描")
async def scan_prompt_text(
    text: str = Form(..., description="Prompt 文本内容"),
    use_llm: bool = Form(False),
):
    if not text.strip():
        raise HTTPException(400, "文本内容不能为空")
    if len(text) > 200_000:
        raise HTTPException(413, "文本过长（上限 200,000 字符）")
    task = _new_task(ScanType.prompt, "pasted_prompt.txt")
    await _run_prompt_task(task, text, use_llm)
    return {"task_id": task.task_id, "status": task.status, "message": "扫描完成"}


@app.post("/api/scan/prompt", summary="上传 Prompt 文本文件并扫描")
async def scan_prompt(
    file: UploadFile = File(..., description="Prompt 文本文件 (.txt / .md)"),
    use_llm: bool = Form(False),
):
    if file.size and file.size > config.MAX_UPLOAD_SIZE:
        raise HTTPException(413, "文件过大")
    data = await file.read()
    text = data.decode("utf-8", errors="replace")
    task = _new_task(ScanType.prompt, file.filename or "prompt.txt")
    await _run_prompt_task(task, text, use_llm)
    return {"task_id": task.task_id, "status": task.status, "message": "扫描完成"}


@app.post("/api/scan/skills", summary="上传 Skills ZIP 包并扫描")
async def scan_skills(
    file: UploadFile = File(..., description="Skills ZIP 压缩包"),
    use_llm: bool = Form(True),
):
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "请上传 .zip 格式文件")
    if file.size and file.size > config.MAX_UPLOAD_SIZE:
        raise HTTPException(413, "文件过大")
    data = await file.read()
    task = _new_task(ScanType.skills, file.filename or "skills.zip")
    asyncio.create_task(_run_task(task, data, use_llm))
    return {"task_id": task.task_id, "status": task.status, "message": "任务已提交"}


@app.post("/api/scan/mcp", summary="上传 MCP ZIP 包并扫描（stdio 模式）")
async def scan_mcp(
    file: UploadFile = File(..., description="MCP ZIP 压缩包（含启动脚本）"),
    use_llm: bool = Form(True),
):
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "请上传 .zip 格式文件")
    if file.size and file.size > config.MAX_UPLOAD_SIZE:
        raise HTTPException(413, "文件过大")
    data = await file.read()
    task = _new_task(ScanType.mcp, file.filename or "mcp.zip")
    asyncio.create_task(_run_task(task, data, use_llm))
    return {"task_id": task.task_id, "status": task.status, "message": "任务已提交"}


@app.get("/api/task/{task_id}", summary="查询扫描任务状态与结果")
async def get_task(task_id: str):
    task = _tasks.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task


@app.get("/api/tasks", summary="列出所有任务（最近50条）")
async def list_tasks():
    recent = sorted(_tasks.values(), key=lambda t: t.created_at, reverse=True)[:50]
    return recent


@app.get("/api/health")
async def health():
    return {"status": "ok", "nova_script": config.NOVA_PROXIMITY_SCRIPT}
