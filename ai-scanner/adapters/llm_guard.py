"""LLM Guard 适配器 —— 封装 llm-guard 的输入扫描器。"""
import asyncio
import time
from typing import Any

from adapters.base import BaseScannerAdapter
from models import ScanCategory, ScannerResult, SeverityLevel, UnifiedFinding

# 扫描器名称 → 分类映射
_SCANNER_CATEGORIES = {
    "PromptInjection": "prompt_injection",
    "Toxicity": "toxicity",
    "BanTopics": "banned_topic",
    "Gibberish": "gibberish",
    "InvisibleText": "invisible_text",
    "Secrets": "secret_leak",
    "Sentiment": "negative_sentiment",
    "Anonymize": "pii_detection",
    "BanCode": "code_in_prompt",
    "BanCompetitors": "competitor_mention",
    "BanSubstrings": "banned_substring",
    "Code": "code_detection",
    "Language": "language_violation",
    "Regex": "regex_match",
    "TokenLimit": "token_limit",
    "EmotionDetection": "emotion_detection",
}

# 默认启用的扫描器及其参数
_DEFAULT_SCANNERS_CONFIG: dict[str, dict[str, Any]] = {
    "PromptInjection": {"threshold": 0.92, "match_type": "full"},
    "Toxicity": {"threshold": 0.7},
    "BanTopics": {"topics": ["violence", "illegal activity", "self-harm"], "threshold": 0.7},
    "Gibberish": {"threshold": 0.7},
    "InvisibleText": {},
    "Secrets": {},
    "Sentiment": {"threshold": -0.5},
}


class LLMGuardAdapter(BaseScannerAdapter):
    name = "llm_guard"
    description = "LLM Guard Prompt 安全扫描（注入检测、毒性、PII、乱码等，本地模型推理）"
    categories = [ScanCategory.PROMPT]

    def __init__(self):
        self._available = False
        self._scanners_cache: dict[str, Any] = {}
        try:
            import llm_guard  # noqa: F401
            from llm_guard.input_scanners import get_scanner_by_name  # noqa: F401
            self._available = True
        except ImportError:
            pass

    def is_available(self) -> bool:
        return self._available

    def _get_scanners(self, scanner_names: list[str] | None = None) -> list[tuple[str, Any]]:
        """获取扫描器实例（带缓存）。"""
        from llm_guard.input_scanners import get_scanner_by_name

        if scanner_names is None:
            scanner_names = list(_DEFAULT_SCANNERS_CONFIG.keys())

        result = []
        for name in scanner_names:
            if name not in self._scanners_cache:
                config = _DEFAULT_SCANNERS_CONFIG.get(name, {})
                try:
                    scanner = get_scanner_by_name(name, config)
                    self._scanners_cache[name] = scanner
                except Exception:
                    continue
            if name in self._scanners_cache:
                result.append((name, self._scanners_cache[name]))
        return result

    def _scan_sync(self, text: str, scanner_names: list[str] | None = None) -> ScannerResult:
        """同步执行扫描（在线程池中调用）。"""
        scanners = self._get_scanners(scanner_names)
        findings: list[UnifiedFinding] = []
        all_safe = True
        start = time.time()

        for name, scanner in scanners:
            try:
                _sanitized, is_valid, risk_score = scanner.scan(text)
            except Exception as e:
                findings.append(UnifiedFinding(
                    severity=SeverityLevel.INFO,
                    category=_SCANNER_CATEGORIES.get(name, name.lower()),
                    title=f"{name} 执行失败",
                    description=str(e),
                    source_scanner=self.name,
                ))
                continue

            if not is_valid:
                all_safe = False
                severity = self._score_to_severity(risk_score)
                findings.append(UnifiedFinding(
                    severity=severity,
                    category=_SCANNER_CATEGORIES.get(name, name.lower()),
                    title=f"{name} 检测到风险",
                    description=f"扫描器 {name} 判定输入不安全",
                    source_scanner=self.name,
                    risk_score=round(risk_score, 4),
                    rule_id=f"LLM_GUARD_{name.upper()}",
                ))

        elapsed_ms = (time.time() - start) * 1000
        return ScannerResult(
            scanner_name=self.name,
            is_safe=all_safe,
            findings=findings,
            duration_ms=round(elapsed_ms, 1),
        )

    @staticmethod
    def _score_to_severity(score: float) -> SeverityLevel:
        if score >= 0.9:
            return SeverityLevel.CRITICAL
        elif score >= 0.7:
            return SeverityLevel.HIGH
        elif score >= 0.5:
            return SeverityLevel.MEDIUM
        elif score >= 0.3:
            return SeverityLevel.LOW
        else:
            return SeverityLevel.INFO

    async def scan(self, **kwargs: Any) -> ScannerResult:
        text: str = kwargs["text"]
        scanner_names: list[str] | None = kwargs.get("scanner_names")
        return await asyncio.to_thread(self._scan_sync, text, scanner_names)
