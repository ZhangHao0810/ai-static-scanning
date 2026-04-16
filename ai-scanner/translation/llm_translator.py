"""LLM 翻译器 - 使用 LLM 进行文本翻译。

本模块负责调用 LLM 进行批量翻译，支持去重和失败降级。
"""

from __future__ import annotations
import logging
from typing import Any

logger = logging.getLogger(__name__)


class LLMTranslator:
    """LLM 翻译器 - 批量翻译文本到中文。

    特性：
    - 批量翻译多段文本
    - 自动去重
    - 失败降级（返回原文）
    - 复用项目既有 LLM 配置
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        evaluator: str = "openai",
    ):
        """初始化 LLM 翻译器。

        Args:
            api_key: LLM API 密钥
            base_url: LLM API 基础 URL
            model: 模型名称
            evaluator: 评估器类型（openai/anthropic）
        """
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.evaluator = evaluator.lower()

    def _build_translation_prompt(self, texts: list[str]) -> str:
        """构建翻译提示词。

        Args:
            texts: 待翻译文本列表

        Returns:
            翻译提示词
        """
        # 构建批量翻译提示词
        items = "\n".join(f"{i+1}. {text}" for i, text in enumerate(texts))

        prompt = f"""请将以下英文文本翻译成中文。要求：

1. 忠实翻译，不要总结、扩写或缩写
2. 保持原文的安全结论强度
3. 不要翻译代码、路径、URL、命令、规则 ID、枚举名
4. 遇到技术标识符时保持原文
5. 按原顺序返回翻译结果，每行一条，格式为 "序号. 翻译结果"

待翻译文本：
{items}

请直接返回翻译结果，不要添加额外说明。"""

        return prompt

    def _parse_translation_response(
        self,
        response_text: str,
        original_texts: list[str],
    ) -> dict[str, str]:
        """解析翻译响应。

        Args:
            response_text: LLM 响应文本
            original_texts: 原始文本列表

        Returns:
            原文 -> 译文的映射
        """
        result: dict[str, str] = {}
        lines = response_text.strip().split("\n")

        for i, original in enumerate(original_texts):
            # 尝试找到对应序号的翻译
            expected_prefix = f"{i+1}. "
            translated = None

            for line in lines:
                line = line.strip()
                if line.startswith(expected_prefix):
                    translated = line[len(expected_prefix):].strip()
                    break

            if translated:
                result[original] = translated
            else:
                # 翻译失败，保留原文
                logger.warning("Failed to parse translation for text %d, keeping original", i)
                result[original] = original

        return result

    async def translate_batch(self, texts: list[str]) -> dict[str, str]:
        """批量翻译文本。

        Args:
            texts: 待翻译文本列表

        Returns:
            原文 -> 译文的映射，翻译失败的项保留原文
        """
        if not texts:
            return {}

        # 去重
        unique_texts = list(dict.fromkeys(texts))

        if not self.api_key:
            logger.warning("LLM API key not configured, translation disabled")
            return {text: text for text in unique_texts}

        try:
            # 调用 LLM
            prompt = self._build_translation_prompt(unique_texts)
            response_text = await self._call_llm(prompt)

            # 解析响应
            translations = self._parse_translation_response(response_text, unique_texts)
            return translations

        except Exception as e:
            logger.exception("Translation failed: %s", e)
            # 失败时返回原文
            return {text: text for text in unique_texts}

    async def _call_llm(self, prompt: str) -> str:
        """调用 LLM API。

        Args:
            prompt: 提示词

        Returns:
            LLM 响应文本
        """
        import httpx

        # 构建请求
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        # 兼容 OpenAI 格式
        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.base_url.rstrip('/')}/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

            # 提取响应文本
            if "choices" in data and len(data["choices"]) > 0:
                return data["choices"][0]["message"]["content"]
            else:
                raise ValueError("Invalid LLM response format")
