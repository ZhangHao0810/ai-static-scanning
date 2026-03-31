"""API Key 鉴权依赖（Phase 1.6）。

仅应用于 /v1/* 路径；legacy /api/* 已于 Phase 1.8 完全下线。
"""
from __future__ import annotations

from fastapi import Header, Request

from api_errors import ApiError


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None),
) -> None:
    """FastAPI 依赖：校验 X-API-Key。

    - API_AUTH_ENABLED=false 时直接放行（本地开发模式）
    - API_AUTH_ENABLED=true 时：
        - 缺少 key -> 401 UNAUTHORIZED
        - key 不合法 -> 401 INVALID_API_KEY
    """
    import config
    if not config.API_AUTH_ENABLED:
        return
    if x_api_key is None:
        raise ApiError("UNAUTHORIZED", "Missing API key")
    if x_api_key not in config.API_KEYS:
        raise ApiError("INVALID_API_KEY", "Invalid API key")
