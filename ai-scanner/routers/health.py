"""健康检查与扫描器发现路由。"""
from fastapi import APIRouter

from models import ScannerInfo

router = APIRouter(prefix="/api", tags=["health"])


def _get_adapter_registry():
    """延迟导入，避免循环依赖。"""
    from main import get_adapters
    return get_adapters()


@router.get("/health", summary="健康检查")
async def health():
    adapters = _get_adapter_registry()
    available = [a.name for a in adapters if a.is_available()]
    return {
        "status": "ok",
        "version": "1.0.0",
        "available_scanners": available,
    }


@router.get("/scanners", summary="列出所有扫描器及其状态")
async def list_scanners() -> list[ScannerInfo]:
    adapters = _get_adapter_registry()
    return [
        ScannerInfo(
            name=a.name,
            categories=a.categories,
            available=a.is_available(),
            description=a.description,
        )
        for a in adapters
    ]
