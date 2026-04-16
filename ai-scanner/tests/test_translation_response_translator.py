"""响应翻译器测试。"""

from __future__ import annotations
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from unittest.mock import AsyncMock

from models_v1 import (
    ScanResult,
    ScanType,
    ScanStatus,
    ScanSummary,
    ResultSemantics,
    SeverityLevel,
    UnifiedFinding,
    FindingEvidence,
    EngineResult,
    EngineStatus,
)
from translation.response_translator import ResponseTranslator
from translation.field_selector import FieldSelector
from translation.value_guard import ValueGuard
from translation.llm_translator import LLMTranslator


class FakeLLMTranslator:
    """假的 LLM 翻译器，用于测试。"""

    def __init__(self, translations: dict[str, str] | None = None, should_fail: bool = False):
        self.translations = translations or {}
        self.should_fail = should_fail
        self.called_texts = []

    async def translate_batch(self, texts: list[str]) -> dict[str, str]:
        """模拟批量翻译。"""
        self.called_texts.extend(texts)

        if self.should_fail:
            # 模拟翻译失败，返回原文
            return {text: text for text in texts}

        # 返回预设的翻译或原文
        return {text: self.translations.get(text, text) for text in texts}


class TestResponseTranslator:
    """测试响应翻译器。"""

    def test_empty_findings_returns_unchanged(self):
        """测试空 findings 返回不变。"""
        translator = ResponseTranslator(
            llm_translator=FakeLLMTranslator(),
        )

        result = ScanResult(
            scan_id="test-001",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=ScanSummary(
                result_semantics=ResultSemantics.NO_FINDINGS,
                overall_safe=True,
                total_findings=0,
            ),
            findings=[],
            engine_results=[],
        )

        import asyncio
        translated = asyncio.run(translator.translate(result))

        assert translated.scan_id == result.scan_id
        assert len(translated.findings) == 0

    @pytest.mark.asyncio
    async def test_translate_title_description_remediation(self):
        """测试翻译 title、description、remediation。"""
        fake_translator = FakeLLMTranslator(translations={
            "Prompt injection detected": "检测到提示词注入",
            "The prompt tries to bypass safety": "该提示词试图绕过安全检查",
            "Validate user input": "验证用户输入",
        })

        translator = ResponseTranslator(
            llm_translator=fake_translator,
        )

        result = ScanResult(
            scan_id="test-002",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=ScanSummary(
                result_semantics=ResultSemantics.FINDINGS_DETECTED,
                overall_safe=False,
                total_findings=1,
            ),
            findings=[
                UnifiedFinding(
                    engine="llm_guard",
                    category="prompt_injection",
                    severity=SeverityLevel.HIGH,
                    title="Prompt injection detected",
                    description="The prompt tries to bypass safety",
                    remediation="Validate user input",
                )
            ],
            engine_results=[],
        )

        translated = await translator.translate(result)

        assert translated.findings[0].title == "检测到提示词注入"
        assert translated.findings[0].description == "该提示词试图绕过安全检查"
        assert translated.findings[0].remediation == "验证用户输入"

    @pytest.mark.asyncio
    async def test_category_matched_rule_snippet_unchanged(self):
        """测试 category、matched_rule、snippet 保持不变。"""
        fake_translator = FakeLLMTranslator(translations={
            "Dangerous code detected": "检测到危险代码",
        })

        translator = ResponseTranslator(
            llm_translator=fake_translator,
        )

        result = ScanResult(
            scan_id="test-003",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=ScanSummary(
                result_semantics=ResultSemantics.FINDINGS_DETECTED,
                overall_safe=False,
                total_findings=1,
            ),
            findings=[
                UnifiedFinding(
                    engine="llm_guard",
                    category="code_injection",
                    severity=SeverityLevel.CRITICAL,
                    title="Dangerous code detected",
                    description="Code injection attempt",
                    evidence=FindingEvidence(
                        snippet="eval(user_input)",
                        matched_rule="RULE_CODE_001",
                    ),
                )
            ],
            engine_results=[],
        )

        translated = await translator.translate(result)

        # category 不变
        assert translated.findings[0].category == "code_injection"

        # evidence 不变
        assert translated.findings[0].evidence.snippet == "eval(user_input)"
        assert translated.findings[0].evidence.matched_rule == "RULE_CODE_001"

    @pytest.mark.asyncio
    async def test_chinese_text_not_sent_to_translator(self):
        """测试中文文本不会被送去翻译。"""
        fake_translator = FakeLLMTranslator()

        translator = ResponseTranslator(
            llm_translator=fake_translator,
        )

        result = ScanResult(
            scan_id="test-004",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=ScanSummary(
                result_semantics=ResultSemantics.FINDINGS_DETECTED,
                overall_safe=False,
                total_findings=1,
            ),
            findings=[
                UnifiedFinding(
                    engine="llm_guard",
                    category="prompt_injection",
                    severity=SeverityLevel.HIGH,
                    title="检测到提示词注入",
                    description="该提示词试图绕过安全检查",
                    remediation="验证用户输入",
                )
            ],
            engine_results=[],
        )

        translated = await translator.translate(result)

        # 中文文本应该被值保护器跳过，不会进入翻译器
        assert len(fake_translator.called_texts) == 0

        # 结果保持不变
        assert translated.findings[0].title == "检测到提示词注入"
        assert translated.findings[0].description == "该提示词试图绕过安全检查"

    @pytest.mark.asyncio
    async def test_translation_failure_keeps_original(self):
        """测试翻译失败时保留原值。"""
        fake_translator = FakeLLMTranslator(should_fail=True)

        translator = ResponseTranslator(
            llm_translator=fake_translator,
        )

        result = ScanResult(
            scan_id="test-005",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=ScanSummary(
                result_semantics=ResultSemantics.FINDINGS_DETECTED,
                overall_safe=False,
                total_findings=1,
            ),
            findings=[
                UnifiedFinding(
                    engine="llm_guard",
                    category="prompt_injection",
                    severity=SeverityLevel.HIGH,
                    title="Prompt injection detected",
                    description="Dangerous prompt",
                )
            ],
            engine_results=[],
        )

        translated = await translator.translate(result)

        # 翻译失败，保留原值
        assert translated.findings[0].title == "Prompt injection detected"
        assert translated.findings[0].description == "Dangerous prompt"

    @pytest.mark.asyncio
    async def test_metadata_translation_with_enable_flag(self):
        """测试 metadata 字段根据开关决定是否翻译。"""
        fake_translator = FakeLLMTranslator(translations={
            "malicious": "恶意的",
            "high risk": "高风险",
        })

        # 启用 metadata 翻译
        translator_enabled = ResponseTranslator(
            llm_translator=fake_translator,
            field_selector=FieldSelector(enable_metadata_fields=True),
        )

        result = ScanResult(
            scan_id="test-006",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=ScanSummary(
                result_semantics=ResultSemantics.FINDINGS_DETECTED,
                overall_safe=False,
                total_findings=1,
            ),
            findings=[
                UnifiedFinding(
                    engine="skill_scanner",
                    category="malicious_behavior",
                    severity=SeverityLevel.CRITICAL,
                    title="Malicious skill detected",
                    description="Skill exhibits malicious behavior",
                    metadata={
                        "threat_type": "malicious",
                        "classification": "high risk",
                    },
                )
            ],
            engine_results=[],
        )

        translated = await translator_enabled.translate(result)

        # metadata 字段应该被翻译
        assert translated.findings[0].metadata["threat_type"] == "恶意的"
        assert translated.findings[0].metadata["classification"] == "高风险"

        # 禁用 metadata 翻译
        fake_translator2 = FakeLLMTranslator(translations={
            "Malicious skill detected": "检测到恶意技能",
        })
        translator_disabled = ResponseTranslator(
            llm_translator=fake_translator2,
            field_selector=FieldSelector(enable_metadata_fields=False),
        )

        result2 = ScanResult(
            scan_id="test-007",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=ScanSummary(
                result_semantics=ResultSemantics.FINDINGS_DETECTED,
                overall_safe=False,
                total_findings=1,
            ),
            findings=[
                UnifiedFinding(
                    engine="skill_scanner",
                    category="malicious_behavior",
                    severity=SeverityLevel.CRITICAL,
                    title="Malicious skill detected",
                    description="Skill exhibits malicious behavior",
                    metadata={
                        "threat_type": "malicious",
                        "classification": "high risk",
                    },
                )
            ],
            engine_results=[],
        )

        translated2 = await translator_disabled.translate(result2)

        # metadata 字段不应该被翻译
        assert translated2.findings[0].metadata["threat_type"] == "malicious"
        assert translated2.findings[0].metadata["classification"] == "high risk"

    @pytest.mark.asyncio
    async def test_value_guard_protects_identifiers(self):
        """测试值保护器保护技术标识符。"""
        fake_translator = FakeLLMTranslator(translations={
            "Risk detected": "检测到风险",
        })

        translator = ResponseTranslator(
            llm_translator=fake_translator,
        )

        result = ScanResult(
            scan_id="test-008",
            scan_type=ScanType.PROMPT,
            status=ScanStatus.COMPLETED,
            summary=ScanSummary(
                result_semantics=ResultSemantics.FINDINGS_DETECTED,
                overall_safe=False,
                total_findings=1,
            ),
            findings=[
                UnifiedFinding(
                    engine="llm_guard",
                    category="prompt_injection",
                    severity=SeverityLevel.HIGH,
                    title="Risk detected",
                    description="src/main.py",  # 路径，应该被保护
                    remediation="http://example.com",  # URL，应该被保护
                )
            ],
            engine_results=[],
        )

        translated = await translator.translate(result)

        # title 应该被翻译
        assert translated.findings[0].title == "检测到风险"

        # description 和 remediation 是技术标识符，应该被保护
        assert translated.findings[0].description == "src/main.py"
        assert translated.findings[0].remediation == "http://example.com"

        # 翻译器不应该收到这些值
        assert "src/main.py" not in fake_translator.called_texts
        assert "http://example.com" not in fake_translator.called_texts
