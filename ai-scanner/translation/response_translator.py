"""响应翻译器 - 翻译 ScanResult 中的允许字段。

本模块负责协调字段选择、值保护和 LLM 翻译，
对 ScanResult 进行原位翻译。
"""

from __future__ import annotations
import logging
from typing import Any

from models_v1 import ScanResult, UnifiedFinding
from translation.field_selector import FieldSelector
from translation.value_guard import ValueGuard
from translation.llm_translator import LLMTranslator

logger = logging.getLogger(__name__)


class ResponseTranslator:
    """响应翻译器 - 翻译 ScanResult 中的允许字段。

    工作流程：
    1. 遍历 findings，收集白名单字段的可翻译值
    2. 去重并批量调用 LLM 翻译
    3. 将翻译结果原位写回对应字段
    4. 返回结构不变的 ScanResult
    """

    def __init__(
        self,
        llm_translator: LLMTranslator,
        field_selector: FieldSelector | None = None,
        value_guard: ValueGuard | None = None,
    ):
        """初始化响应翻译器。

        Args:
            llm_translator: LLM 翻译器实例
            field_selector: 字段选择器（默认创建新实例）
            value_guard: 值保护器（默认创建新实例）
        """
        self.llm_translator = llm_translator
        self.field_selector = field_selector or FieldSelector()
        self.value_guard = value_guard or ValueGuard()

    async def translate(self, scan_result: ScanResult) -> ScanResult:
        """翻译 ScanResult 中的允许字段。

        Args:
            scan_result: 原始扫描结果

        Returns:
            翻译后的扫描结果（结构不变）
        """
        if not scan_result.findings:
            return scan_result

        # 收集待翻译的文本
        translation_tasks: list[tuple[int, str, str]] = []  # (finding_index, field_path, text)

        for idx, finding in enumerate(scan_result.findings):
            # 检查顶层字段
            for field_name in ["title", "description", "remediation"]:
                if self.field_selector.is_translatable_field(field_name):
                    value = getattr(finding, field_name, None)
                    if value and self.value_guard.is_translatable(value):
                        translation_tasks.append((idx, field_name, value))

            # 检查 metadata 字段
            if finding.metadata:
                for meta_key, meta_value in finding.metadata.items():
                    field_path = f"metadata.{meta_key}"
                    if self.field_selector.is_translatable_field(field_path):
                        if self.value_guard.is_translatable(meta_value):
                            translation_tasks.append((idx, field_path, meta_value))

        if not translation_tasks:
            return scan_result

        # 提取唯一文本
        unique_texts = list(dict.fromkeys(task[2] for task in translation_tasks))

        # 批量翻译
        translations = await self.llm_translator.translate_batch(unique_texts)

        # 原位写回
        for finding_idx, field_path, original_text in translation_tasks:
            translated_text = translations.get(original_text, original_text)

            if "." in field_path:
                # metadata 字段
                _, meta_key = field_path.split(".", 1)
                scan_result.findings[finding_idx].metadata[meta_key] = translated_text
            else:
                # 顶层字段
                setattr(scan_result.findings[finding_idx], field_path, translated_text)

        return scan_result
