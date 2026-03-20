"""Pydantic models for API request/response."""
from pydantic import BaseModel
from typing import Optional, Any
from enum import Enum


class ScanType(str, Enum):
    prompt = "prompt"
    skills = "skills"
    mcp = "mcp"


class TaskStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class ScanTask(BaseModel):
    task_id: str
    scan_type: ScanType
    status: TaskStatus
    filename: str
    created_at: str
    finished_at: Optional[str] = None
    error: Optional[str] = None
    result: Optional[dict[str, Any]] = None


class ScanResponse(BaseModel):
    task_id: str
    status: TaskStatus
    message: str
