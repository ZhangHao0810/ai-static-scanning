"""扫描适配器抽象基类。"""
from abc import ABC, abstractmethod
from typing import Any

from models import ScanCategory, ScannerResult


class BaseScannerAdapter(ABC):
    """所有扫描适配器的基类。"""

    name: str = ""
    description: str = ""
    categories: list[ScanCategory] = []

    @abstractmethod
    async def scan(self, **kwargs: Any) -> ScannerResult:
        """执行扫描并返回归一化结果。"""

    @abstractmethod
    def is_available(self) -> bool:
        """检查此适配器是否可用（依赖是否就绪）。"""
