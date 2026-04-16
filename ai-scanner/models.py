"""统一 Pydantic 数据模型。"""
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel


# ── 枚举 ──────────────────────────────────────────

class ScanCategory(str, Enum):
    PROMPT = "prompt"
    SKILLS = "skills"
    MCP = "mcp"


class SeverityLevel(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"
    SAFE = "safe"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


# ── 核心结果模型 ──────────────────────────────────

class UnifiedFinding(BaseModel):
    """跨工具统一的扫描发现。"""
    rule_id: Optional[str] = None
    severity: SeverityLevel
    category: str  # prompt_injection, data_exfiltration, toxicity, ...
    title: str
    description: str
    source_scanner: str  # llm_guard / nova / cisco_skill / cisco_mcp
    file_path: Optional[str] = None
    line_number: Optional[int] = None
    snippet: Optional[str] = None
    remediation: Optional[str] = None
    risk_score: Optional[float] = None  # 0.0~1.0
    metadata: dict[str, Any] = {}


class ScannerResult(BaseModel):
    """单个扫描器的结果。"""
    scanner_name: str
    is_safe: bool
    findings: list[UnifiedFinding] = []
    duration_ms: float = 0.0
    error: Optional[str] = None
    metadata: dict[str, Any] = {}


class ScanResult(BaseModel):
    """整体扫描结果（聚合多个扫描器）。"""
    scan_id: str
    scan_category: ScanCategory
    target: str  # 文件名、URL 或文本片段
    overall_safe: bool
    overall_severity: SeverityLevel
    scanner_results: list[ScannerResult] = []
    total_findings: int = 0
    severity_counts: dict[str, int] = {}
    created_at: str
    finished_at: Optional[str] = None


class ScanTask(BaseModel):
    """异步任务包装。"""
    task_id: str
    scan_category: ScanCategory
    status: TaskStatus
    target: str
    created_at: str
    finished_at: Optional[str] = None
    error: Optional[str] = None
    result: Optional[ScanResult] = None


# ── 请求模型 ─────────────────────────────────────

class PromptScanRequest(BaseModel):
    text: str
    scanners: Optional[list[str]] = None  # ["llm_guard", "nova"]
    llm_guard_scanners: Optional[list[str]] = None  # ["PromptInjection", "Toxicity", ...]
    use_llm_evaluation: bool = False


class MCPRemoteScanRequest(BaseModel):
    server_url: str
    scanners: Optional[list[str]] = None
    scan_tools: bool = True
    scan_prompts: bool = True
    scan_resources: bool = True


# ── 响应模型 ─────────────────────────────────────

class TaskResponse(BaseModel):
    task_id: str
    status: TaskStatus
    message: str


class ScannerInfo(BaseModel):
    name: str
    categories: list[ScanCategory]
    available: bool
    description: str
