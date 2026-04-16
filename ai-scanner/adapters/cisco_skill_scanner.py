"""Cisco Skill Scanner 适配器。"""
import asyncio
import time
from typing import Any

from adapters.base import BaseScannerAdapter
from models import ScanCategory, ScannerResult, SeverityLevel, UnifiedFinding
import config


class CiscoSkillScannerAdapter(BaseScannerAdapter):
    name = "cisco_skill"
    description = "Cisco Skill Scanner（静态规则 + YARA + AST + 行为分析，扫描 Agent Skills 包）"
    categories = [ScanCategory.SKILLS]

    def __init__(self):
        self._available = False
        try:
            from skill_scanner import SkillScanner  # noqa: F401
            self._available = True
        except ImportError:
            pass

    def is_available(self) -> bool:
        return self._available

    def _resolve_llm_model(self) -> str | None:
        """为 LiteLLM 路径解析模型名。"""
        model = config.LLM_MODEL or None
        if not model:
            return None
        if "/" in model:
            return model
        if config.LLM_EVALUATOR.lower() == "openai" and config.LLM_BASE_URL:
            return f"openai/{model}"
        return model

    def _scan_sync(self, skill_path: str, use_llm: bool = False) -> ScannerResult:
        from skill_scanner import SkillScanner
        from skill_scanner.core.analyzer_factory import build_analyzers
        from skill_scanner.core.scan_policy import ScanPolicy

        start = time.time()
        findings: list[UnifiedFinding] = []

        try:
            policy = ScanPolicy.default()
            analyzers = build_analyzers(
                policy,
                use_behavioral=use_llm,
                use_llm=use_llm,
                llm_model=self._resolve_llm_model(),
                llm_api_key=config.LLM_API_KEY or None,
                llm_base_url=config.LLM_BASE_URL or None,
                llm_api_version=config.LLM_API_VERSION or None,
            )

            scanner = SkillScanner(analyzers=analyzers, policy=policy)
            result = scanner.scan_skill(skill_path)
        except Exception as e:
            return ScannerResult(
                scanner_name=self.name,
                is_safe=True,
                findings=[],
                duration_ms=round((time.time() - start) * 1000, 1),
                error=str(e),
            )

        severity_map = {
            "CRITICAL": SeverityLevel.CRITICAL,
            "HIGH": SeverityLevel.HIGH,
            "MEDIUM": SeverityLevel.MEDIUM,
            "LOW": SeverityLevel.LOW,
            "INFO": SeverityLevel.INFO,
            "SAFE": SeverityLevel.SAFE,
        }

        for finding in result.findings:
            sev_str = str(getattr(finding, "severity", "MEDIUM")).upper()
            findings.append(UnifiedFinding(
                rule_id=getattr(finding, "rule_id", None),
                severity=severity_map.get(sev_str, SeverityLevel.MEDIUM),
                category=str(getattr(finding, "category", "unknown")),
                title=getattr(finding, "title", "Unknown finding"),
                description=getattr(finding, "description", ""),
                source_scanner=self.name,
                file_path=getattr(finding, "file_path", None),
                line_number=getattr(finding, "line_number", None),
                snippet=getattr(finding, "snippet", None),
                remediation=getattr(finding, "remediation", None),
            ))

        return ScannerResult(
            scanner_name=self.name,
            is_safe=getattr(result, "is_safe", len(findings) == 0),
            findings=findings,
            duration_ms=round((time.time() - start) * 1000, 1),
        )

    async def scan(self, **kwargs: Any) -> ScannerResult:
        path = kwargs["path"]
        use_llm = kwargs.get("use_llm", False)
        return await asyncio.to_thread(self._scan_sync, path, use_llm)
