"""共享错误层（Phase 1.6）。

包含：
- ApiError 异常类
- 错误码 -> HTTP 状态码映射表
- 统一错误响应构造器
- ZipSecurityError / URLSecurityError 转换辅助
- FastAPI 异常处理器注册函数
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exception_handlers import (
    http_exception_handler as _default_http_handler,
    request_validation_exception_handler as _default_validation_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

# ── 错误码 -> HTTP 状态码映射 ─────────────────────────────

_ERROR_CODE_TO_STATUS: dict[str, int] = {
    # 认证与授权
    "UNAUTHORIZED": 401,
    "INVALID_API_KEY": 401,
    "API_KEY_DISABLED": 403,
    "FORBIDDEN": 403,
    # 请求校验
    "VALIDATION_ERROR": 422,
    "MISSING_REQUIRED_FIELD": 422,
    "INVALID_FIELD_VALUE": 422,
    "UNSUPPORTED_SCAN_TYPE": 400,
    "UNSUPPORTED_TARGET_MODE": 400,
    "UNSUPPORTED_ENGINE": 400,
    "INVALID_REQUEST_BODY": 400,
    # 上传与输入安全
    "UPLOAD_TOO_LARGE": 413,
    "UNSUPPORTED_FILE_TYPE": 415,
    "EMPTY_INPUT": 400,
    "TEXT_TOO_LONG": 413,
    "ZIP_ENTRY_LIMIT_EXCEEDED": 400,
    "ZIP_UNCOMPRESSED_SIZE_EXCEEDED": 400,
    "ZIP_PATH_TRAVERSAL_BLOCKED": 400,
    "INVALID_ARCHIVE": 400,
    # 扫描目标安全
    "INVALID_URL": 400,
    "UNSUPPORTED_URL_SCHEME": 400,
    "SSRF_BLOCKED": 403,
    "PRIVATE_NETWORK_BLOCKED": 403,
    "LOCAL_PATH_DISABLED": 403,
    # 引擎与执行
    "ENGINE_UNAVAILABLE": 503,
    "ENGINE_DISABLED": 503,
    "ENGINE_CONFIGURATION_ERROR": 500,
    "ENGINE_EXECUTION_FAILED": 502,
    "ENGINE_TIMEOUT": 504,
    "UPSTREAM_SERVICE_ERROR": 502,
    # 任务与资源状态
    "SCAN_NOT_FOUND": 404,
    "SCAN_ALREADY_FINISHED": 409,
    "SCAN_NOT_READY": 409,
    "SCAN_CANCEL_NOT_ALLOWED": 409,
    "IDEMPOTENCY_CONFLICT": 409,
    # 系统内部
    "INTERNAL_ERROR": 500,
    "SERVICE_UNAVAILABLE": 503,
    "PERSISTENCE_ERROR": 500,
    "RESULT_DATA_MISSING": 500,
}


# ── ApiError 异常类 ────────────────────────────────────

class ApiError(Exception):
    """统一业务异常，由应用层统一处理器转换为顶层 error 响应。"""

    def __init__(
        self,
        code: str,
        message: str,
        scan_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.scan_id = scan_id
        self.details = details

    @property
    def status_code(self) -> int:
        return _ERROR_CODE_TO_STATUS.get(self.code, 500)


# ── 统一错误响应构造器 ─────────────────────────────────

def make_error_response(
    code: str,
    message: str,
    request_id: str | None = None,
    scan_id: str | None = None,
    details: dict[str, Any] | None = None,
    status_code: int | None = None,
) -> JSONResponse:
    """构造顶层 {"error": {...}} 响应。"""
    http_status = status_code if status_code is not None else _ERROR_CODE_TO_STATUS.get(code, 500)
    body: dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": request_id,
            "scan_id": scan_id,
        }
    }
    return JSONResponse(status_code=http_status, content=body)


def _get_request_id(request: Request) -> str | None:
    """从 request.state 获取 request_id（由中间件或依赖注入）。"""
    return getattr(request.state, "request_id", None)


# ── ZIP / URL 安全异常转换 ─────────────────────────────

def zip_error_to_api_error(exc: Exception) -> ApiError:
    """将 ZipSecurityError 转换为 ApiError。"""
    code = getattr(exc, "error_code", "INVALID_ARCHIVE")
    return ApiError(code=code, message=str(exc))


def url_error_to_api_error(exc: Exception) -> ApiError:
    """将 URLSecurityError 转换为 ApiError。"""
    code = getattr(exc, "error_code", "INVALID_URL")
    message = getattr(exc, "message", str(exc))
    return ApiError(code=code, message=message)


# ── 异常处理器注册 ────────────────────────────────────

def register_exception_handlers(app: FastAPI) -> None:
    """在 FastAPI app 上注册统一异常处理器。"""

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        return make_error_response(
            code=exc.code,
            message=exc.message,
            request_id=_get_request_id(request),
            scan_id=exc.scan_id,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # 只对 /v1/* 路径做统一改写；其余路径回退 FastAPI 默认行为
        if not request.url.path.startswith("/v1/"):
            return await _default_validation_handler(request, exc)
        return make_error_response(
            code="VALIDATION_ERROR",
            message="Request validation failed",
            request_id=_get_request_id(request),
            details={"errors": exc.errors()},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # 只对 /v1/* 路径做统一改写；其余路径回退 Starlette 默认行为
        if not request.url.path.startswith("/v1/"):
            return await _default_http_handler(request, exc)

        # 尝试从 detail 中提取已有错误码，否则根据 HTTP 状态码推断
        detail = exc.detail
        if isinstance(detail, dict) and "error" in detail:
            err = detail["error"]
            code = err.get("code", "INTERNAL_ERROR")
            message = err.get("message", str(exc.detail))
            scan_id = err.get("scan_id")
        elif isinstance(detail, str):
            code = _status_to_code(exc.status_code)
            message = detail
            scan_id = None
        else:
            code = _status_to_code(exc.status_code)
            message = str(detail)
            scan_id = None

        return make_error_response(
            code=code,
            message=message,
            request_id=_get_request_id(request),
            scan_id=scan_id,
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # 只对 /v1/* 路径做统一改写；其余路径回退通用 500
        if not request.url.path.startswith("/v1/"):
            logger.exception("Unhandled exception on legacy route %s", request.url.path)
            return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})
        logger.exception("Unexpected error for request %s", _get_request_id(request))
        return make_error_response(
            code="INTERNAL_ERROR",
            message="An unexpected error occurred",
            request_id=_get_request_id(request),
        )


def _status_to_code(status_code: int) -> str:
    """HTTP 状态码 -> 粗粒度错误码（兜底用）。"""
    _MAP = {
        400: "VALIDATION_ERROR",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "SCAN_NOT_FOUND",
        409: "SCAN_NOT_READY",
        413: "UPLOAD_TOO_LARGE",
        422: "VALIDATION_ERROR",
        500: "INTERNAL_ERROR",
        502: "ENGINE_EXECUTION_FAILED",
        503: "ENGINE_UNAVAILABLE",
        504: "ENGINE_TIMEOUT",
    }
    return _MAP.get(status_code, "INTERNAL_ERROR")
