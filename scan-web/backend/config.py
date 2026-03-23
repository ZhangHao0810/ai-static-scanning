"""Configuration via environment variables."""
import os
from pathlib import Path

# Load .env file if present (simple approach, no extra deps needed)
_env_file = Path(__file__).parent / ".env"
if _env_file.exists():
    for line in _env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

# LLM settings (OpenAI-compatible, supports Qwen/GLM etc.)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_API_BASE = os.getenv("OPENAI_API_BASE", "")  # e.g. https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_EVALUATOR = os.getenv("LLM_EVALUATOR", "openai")  # openai | anthropic | groq | ollama

# Path to nova-proximity directory (relative or absolute)
NOVA_PROXIMITY_DIR = os.getenv(
    "NOVA_PROXIMITY_DIR",
    os.path.join(os.path.dirname(__file__), "..", "..", "nova-proximity")
)
NOVA_PROXIMITY_SCRIPT = os.path.join(NOVA_PROXIMITY_DIR, "novaprox.py")
NOVA_SKILL_RULES = os.path.join(NOVA_PROXIMITY_DIR, "skill_rules.nov")
NOVA_MCP_RULES = os.path.join(NOVA_PROXIMITY_DIR, "skill_rules.nov")
NOVA_PROMPT_RULES = os.path.join(os.path.dirname(__file__), "prompt_rules.nov")
NOVA_LIB_DIR = os.path.join(NOVA_PROXIMITY_DIR, "lib")

# Upload size limit (bytes)
MAX_UPLOAD_SIZE = int(os.getenv("MAX_UPLOAD_SIZE", str(50 * 1024 * 1024)))  # 50MB default
