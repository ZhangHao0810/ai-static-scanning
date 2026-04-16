"""字段白名单选择器 - 确定哪些字段路径允许翻译。

本模块只负责字段路径级别的白名单判断，不做值级别的判断。
"""

from __future__ import annotations
from typing import Literal

# 字段路径类型
FieldPath = Literal[
    "title",
    "description",
    "remediation",
    "metadata.threat_type",
    "metadata.classification",
    "metadata.description",
    "metadata.reason",
    "metadata.summary",
]


class FieldSelector:
    """字段白名单选择器。

    第一阶段白名单：
    - findings[].title
    - findings[].description
    - findings[].remediation

    第二优先级（需要确认后才能启用）：
    - findings[].metadata.threat_type
    - findings[].metadata.classification
    - findings[].metadata.description
    - findings[].metadata.reason
    - findings[].metadata.summary
    """

    # 第一阶段白名单：核心自然语言字段
    _PHASE1_WHITELIST: set[str] = {
        "title",
        "description",
        "remediation",
    }

    # 第二优先级白名单：metadata 中的自然语言字段（默认关闭）
    _PHASE2_WHITELIST: set[str] = {
        "metadata.threat_type",
        "metadata.classification",
        "metadata.description",
        "metadata.reason",
        "metadata.summary",
    }

    def __init__(self, enable_metadata_fields: bool = False):
        """初始化字段选择器。

        Args:
            enable_metadata_fields: 是否启用 metadata 字段翻译（默认 False）
        """
        self._enable_metadata = enable_metadata_fields
        self._whitelist = self._PHASE1_WHITELIST.copy()
        if self._enable_metadata:
            self._whitelist.update(self._PHASE2_WHITELIST)

    def is_translatable_field(self, field_path: str) -> bool:
        """判断字段路径是否在白名单内。

        Args:
            field_path: 字段路径，如 "title", "metadata.description"

        Returns:
            True 如果字段在白名单内
        """
        return field_path in self._whitelist

    def get_whitelist(self) -> set[str]:
        """获取当前启用的白名单。"""
        return self._whitelist.copy()
