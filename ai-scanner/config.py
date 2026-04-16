"""统一配置：从 .env 文件和环境变量加载。"""
import os
from pathlib import Path

# 加载 .env 文件（简单实现，无额外依赖）
_env_file = Path(__file__).parent / ".env"
if _env_file.exists():
    for line in _env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- 共享 LLM 配置 ---
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/")
LLM_API_VERSION = os.getenv("LLM_API_VERSION", "")
LLM_MODEL = os.getenv("LLM_MODEL", "glm-4-flashx-250414")
LLM_EVALUATOR = os.getenv("LLM_EVALUATOR", "openai")
URL_SECURITY_ALLOW_BENCHMARK_DNS = os.getenv(
    "URL_SECURITY_ALLOW_BENCHMARK_DNS", "false"
).lower() in ("true", "1", "yes")

# --- Nova Proximity ---
NOVA_PROXIMITY_DIR = os.getenv(
    "NOVA_PROXIMITY_DIR",
    os.path.join(_BASE_DIR, "nova-proximity"),
)
NOVA_SKILL_RULES = os.getenv(
    "NOVA_SKILL_RULES",
    os.path.join(NOVA_PROXIMITY_DIR, "skill_rules.nov"),
)
NOVA_MCP_RULES = os.getenv(
    "NOVA_MCP_RULES",
    os.path.join(NOVA_PROXIMITY_DIR, "my_rule.nov"),
)

# --- Cisco AI Defense（可选）---
AI_DEFENSE_API_KEY = os.getenv("AI_DEFENSE_API_KEY", "")
AI_DEFENSE_ENDPOINT = os.getenv(
    "AI_DEFENSE_ENDPOINT",
    "https://us.api.inspect.aidefense.security.cisco.com/api/v1",
)

# --- 数据库配置 ---
DB_PATH = os.getenv(
    "DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "scans.db"),
)

# --- 服务配置 ---
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))
MAX_UPLOAD_SIZE = int(os.getenv("MAX_UPLOAD_SIZE", str(50 * 1024 * 1024)))
SCAN_TIMEOUT = int(os.getenv("SCAN_TIMEOUT", "300"))

# --- API 鉴权配置 ---
API_AUTH_ENABLED: bool = os.getenv("API_AUTH_ENABLED", "false").lower() in ("true", "1", "yes")
API_KEYS: set[str] = {
    k.strip() for k in os.getenv("API_KEYS", "").split(",") if k.strip()
}

# --- 响应翻译配置 ---
RESPONSE_TRANSLATION_ENABLED: bool = os.getenv("RESPONSE_TRANSLATION_ENABLED", "true").lower() in ("true", "1", "yes")
RESPONSE_TRANSLATION_TARGET_LANG: str = os.getenv("RESPONSE_TRANSLATION_TARGET_LANG", "zh")
RESPONSE_TRANSLATION_ENABLE_METADATA: bool = os.getenv("RESPONSE_TRANSLATION_ENABLE_METADATA", "false").lower() in ("true", "1", "yes")
