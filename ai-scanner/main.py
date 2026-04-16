"""
AI-Scanner 统一扫描服务
FastAPI 应用入口，聚合 LLM Guard / Nova Proximity / Cisco Skill Scanner / Cisco MCP Scanner。
"""
import path_setup
path_setup.setup()

import uuid
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from adapters.base import BaseScannerAdapter
from api_errors import register_exception_handlers

logger = logging.getLogger(__name__)

app = FastAPI(
    title="AI-Scanner 统一扫描服务",
    description="聚合多种 AI 安全扫描工具，提供统一 REST API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class _RequestIDMiddleware(BaseHTTPMiddleware):
    """为每个请求注入 request_id，并在响应头中返回。"""

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


app.add_middleware(_RequestIDMiddleware)

register_exception_handlers(app)

# ── 适配器注册 ───────────────────────────────────

_adapters: list[BaseScannerAdapter] = []


def _init_adapters():
    """初始化所有适配器，导入失败则跳过。"""
    global _adapters
    adapter_classes = []

    try:
        from adapters.llm_guard import LLMGuardAdapter
        adapter_classes.append(LLMGuardAdapter)
    except Exception:
        pass

    try:
        from adapters.nova_proximity import NovaProximityAdapter
        adapter_classes.append(NovaProximityAdapter)
    except Exception:
        pass

    try:
        from adapters.cisco_skill_scanner import CiscoSkillScannerAdapter
        adapter_classes.append(CiscoSkillScannerAdapter)
    except Exception:
        pass

    try:
        from adapters.cisco_mcp_scanner import CiscoMCPScannerAdapter
        adapter_classes.append(CiscoMCPScannerAdapter)
    except Exception:
        pass

    _adapters = [cls() for cls in adapter_classes]


def get_adapters() -> list[BaseScannerAdapter]:
    return _adapters


def get_adapter(name: str) -> BaseScannerAdapter | None:
    for a in _adapters:
        if a.name == name:
            return a
    return None


# ── 路由注册 ─────────────────────────────────────

# v1 路由 (Phase 1.2)
from routers.v1_scans import router as v1_scans_router, set_repository
app.include_router(v1_scans_router)

# v1 Prompt 路由 (Phase 1.3)
from routers.v1_prompt import router as v1_prompt_router
from routers.v1_prompt import set_repository as set_prompt_repository
from routers.v1_prompt import set_get_adapter
from routers.v1_prompt import set_response_translator as set_prompt_translator
app.include_router(v1_prompt_router)

# v1 Skills 路由 (Phase 1.4)
from routers.v1_skills import router as v1_skills_router
from routers.v1_skills import set_repository as set_skills_repository
from routers.v1_skills import set_get_adapter as set_skills_get_adapter
from routers.v1_skills import set_response_translator as set_skills_translator
app.include_router(v1_skills_router)

# v1 MCP 路由 (Phase 1.5)
from routers.v1_mcp import router as v1_mcp_router
from routers.v1_mcp import set_repository as set_mcp_repository
from routers.v1_mcp import set_get_adapter as set_mcp_get_adapter
from routers.v1_mcp import set_response_translator as set_mcp_translator
app.include_router(v1_mcp_router)


# ── 启动事件 ─────────────────────────────────────

@app.on_event("startup")
async def startup():
    # Phase 1.6: 鉴权启动校验
    import config
    if config.API_AUTH_ENABLED and not config.API_KEYS:
        raise RuntimeError(
            "API_AUTH_ENABLED=true but API_KEYS is empty. "
            "Refusing to start to avoid undefined auth behavior. "
            "Either set API_KEYS or disable API_AUTH_ENABLED."
        )

    _init_adapters()
    available = [a.name for a in _adapters if a.is_available()]
    print(f"[ai-scanner] 已注册适配器: {[a.name for a in _adapters]}")
    print(f"[ai-scanner] 可用适配器: {available}")

    # Phase 1.2: 初始化任务仓储
    import config
    from repositories.sqlite import SQLiteScanTaskRepository

    repo = SQLiteScanTaskRepository(config.DB_PATH)
    await repo.initialize()
    recovered = await repo.recover_interrupted()
    if recovered:
        print(f"[ai-scanner] 已恢复 {recovered} 个中断任务")
    set_repository(repo)
    # Phase 1.3: 注入仓储和适配器获取函数到 v1_prompt
    set_prompt_repository(repo)
    set_get_adapter(get_adapter)
    # Phase 1.4: 注入仓储和适配器获取函数到 v1_skills
    set_skills_repository(repo)
    set_skills_get_adapter(get_adapter)
    # Phase 1.5: 注入仓储和适配器获取函数到 v1_mcp
    set_mcp_repository(repo)
    set_mcp_get_adapter(get_adapter)
    print(f"[ai-scanner] 任务仓储已初始化: {config.DB_PATH}")

    # 初始化响应翻译器（如果启用）
    if config.RESPONSE_TRANSLATION_ENABLED and config.LLM_API_KEY:
        try:
            from translation.llm_translator import LLMTranslator
            from translation.response_translator import ResponseTranslator
            from translation.field_selector import FieldSelector
            from translation.value_guard import ValueGuard

            llm_translator = LLMTranslator(
                api_key=config.LLM_API_KEY,
                base_url=config.LLM_BASE_URL,
                model=config.LLM_MODEL,
                evaluator=config.LLM_EVALUATOR,
            )
            field_selector = FieldSelector(
                enable_metadata_fields=config.RESPONSE_TRANSLATION_ENABLE_METADATA
            )
            value_guard = ValueGuard()
            response_translator = ResponseTranslator(
                llm_translator=llm_translator,
                field_selector=field_selector,
                value_guard=value_guard,
            )

            # 注入到三条路由
            set_prompt_translator(response_translator)
            set_skills_translator(response_translator)
            set_mcp_translator(response_translator)
            print(f"[ai-scanner] 响应翻译已启用: target_lang={config.RESPONSE_TRANSLATION_TARGET_LANG}")
        except Exception as e:
            logger.warning("Failed to initialize response translator: %s", e)
            print(f"[ai-scanner] 响应翻译初始化失败: {e}")
    else:
        print(f"[ai-scanner] 响应翻译未启用")


if __name__ == "__main__":
    import uvicorn
    import config
    uvicorn.run("main:app", host=config.HOST, port=config.PORT, reload=True)
