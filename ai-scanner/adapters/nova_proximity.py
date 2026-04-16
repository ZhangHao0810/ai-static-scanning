"""Nova Proximity 适配器 —— 封装 MCP/Skills/Prompt 三种扫描。"""
import asyncio
import os
import time
from contextlib import contextmanager
from typing import Any

from adapters.base import BaseScannerAdapter
from models import ScanCategory, ScannerResult, SeverityLevel, UnifiedFinding
import config


class NovaProximityAdapter(BaseScannerAdapter):
    name = "nova"
    description = "Nova Proximity 扫描引擎（NOVA 规则 + LLM 语义分析，支持 MCP/Skills/Prompt）"
    categories = [ScanCategory.PROMPT, ScanCategory.SKILLS, ScanCategory.MCP]

    def __init__(self):
        self._available = False
        try:
            from lib.nova_evaluator_lib import NovaEvaluator  # noqa: F401
            from lib.skill_scanner_lib import scan_skills  # noqa: F401
            from lib.mcp_scanner_lib import scan_mcp_server  # noqa: F401
            self._available = True
        except ImportError:
            pass

    def is_available(self) -> bool:
        return self._available

    @contextmanager
    def _sdk_env(self):
        """临时注入底层 SDK 需要的环境变量。"""
        updates: dict[str, str] = {}
        evaluator = config.LLM_EVALUATOR.lower()

        if config.LLM_API_KEY:
            if evaluator == "anthropic":
                updates["ANTHROPIC_API_KEY"] = config.LLM_API_KEY
            else:
                updates["OPENAI_API_KEY"] = config.LLM_API_KEY

        if config.LLM_BASE_URL:
            if evaluator == "anthropic":
                updates["ANTHROPIC_BASE_URL"] = config.LLM_BASE_URL
            else:
                updates["OPENAI_BASE_URL"] = config.LLM_BASE_URL
                updates["OPENAI_API_BASE"] = config.LLM_BASE_URL

        if config.LLM_API_VERSION and evaluator == "azure":
            updates["OPENAI_API_VERSION"] = config.LLM_API_VERSION

        original = {key: os.environ.get(key) for key in updates}
        try:
            os.environ.update(updates)
            yield
        finally:
            for key, value in original.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    # ── Prompt 扫描（通过 NovaEvaluator）──

    def _scan_prompt_sync(self, text: str) -> ScannerResult:
        from lib.nova_evaluator_lib import NovaEvaluator

        start = time.time()
        findings: list[UnifiedFinding] = []

        if not config.LLM_API_KEY:
            return ScannerResult(
                scanner_name=self.name,
                is_safe=True,
                findings=[],
                duration_ms=0,
                error="Nova Prompt 扫描需要配置 LLM_API_KEY",
            )

        try:
            with self._sdk_env():
                evaluator = NovaEvaluator(
                    rule_file_path=config.NOVA_SKILL_RULES,
                    evaluator_type=config.LLM_EVALUATOR,
                    model=config.LLM_MODEL,
                    api_key=config.LLM_API_KEY,
                    base_url=config.LLM_BASE_URL or None,
                )
                result = evaluator.evaluate_prompt(text)
        except Exception as e:
            return ScannerResult(
                scanner_name=self.name,
                is_safe=True,
                findings=[],
                duration_ms=(time.time() - start) * 1000,
                error=str(e),
            )

        matched = result.get("matched", False)
        if matched:
            for rule_name in result.get("matched_rules", []):
                findings.append(UnifiedFinding(
                    rule_id=f"NOVA_{rule_name}",
                    severity=SeverityLevel.HIGH,
                    category="nova_rule_match",
                    title=f"Nova 规则匹配: {rule_name}",
                    description=f"Prompt 匹配了 NOVA 规则 '{rule_name}'",
                    source_scanner=self.name,
                    metadata={
                        "matching_keywords": result.get("per_rule_keywords", {}).get(rule_name, {}),
                    },
                ))

        return ScannerResult(
            scanner_name=self.name,
            is_safe=not matched,
            findings=findings,
            duration_ms=round((time.time() - start) * 1000, 1),
        )

    # ── Skills 扫描 ──

    async def _scan_skills(self, target_path: str, recursive: bool = True) -> ScannerResult:
        from lib.skill_scanner_lib import scan_skills

        start = time.time()
        findings: list[UnifiedFinding] = []

        try:
            result = await scan_skills(
                target_path=target_path,
                verbose=False,
                recursive=recursive,
            )
        except Exception as e:
            return ScannerResult(
                scanner_name=self.name,
                is_safe=True,
                findings=[],
                duration_ms=round((time.time() - start) * 1000, 1),
                error=str(e),
            )

        # 解析 security_flags
        for flag in result.get("security_flags", []):
            severity_map = {
                "critical": SeverityLevel.CRITICAL,
                "high": SeverityLevel.HIGH,
                "medium": SeverityLevel.MEDIUM,
                "low": SeverityLevel.LOW,
            }
            findings.append(UnifiedFinding(
                rule_id=flag.get("type", "").upper(),
                severity=severity_map.get(flag.get("severity", "medium"), SeverityLevel.MEDIUM),
                category=flag.get("type", "unknown"),
                title=flag.get("details", flag.get("type", "Unknown")),
                description=flag.get("details", ""),
                source_scanner=self.name,
                file_path=flag.get("source"),
                line_number=flag.get("line_number"),
                snippet=flag.get("line_content"),
                remediation=flag.get("remediation"),
            ))

        return ScannerResult(
            scanner_name=self.name,
            is_safe=len(findings) == 0,
            findings=findings,
            duration_ms=round((time.time() - start) * 1000, 1),
        )

    # ── MCP 扫描 ──

    async def _scan_mcp(self, target: str, token: str | None = None) -> ScannerResult:
        from lib.mcp_scanner_lib import scan_mcp_server

        start = time.time()
        findings: list[UnifiedFinding] = []

        try:
            result = await scan_mcp_server(
                target=target,
                token=token,
                timeout=config.SCAN_TIMEOUT,
                verbose=False,
            )
        except Exception as e:
            return ScannerResult(
                scanner_name=self.name,
                is_safe=True,
                findings=[],
                duration_ms=round((time.time() - start) * 1000, 1),
                error=str(e),
            )

        # 汇总扫描结果中的 errors
        for err in result.get("errors", []):
            findings.append(UnifiedFinding(
                severity=SeverityLevel.INFO,
                category="mcp_scan_error",
                title="MCP 扫描异常",
                description=str(err),
                source_scanner=self.name,
            ))

        return ScannerResult(
            scanner_name=self.name,
            is_safe=len(findings) == 0,
            findings=findings,
            duration_ms=round((time.time() - start) * 1000, 1),
            metadata={"raw_result": result} if result else {},
        )

    # ── 统一入口 ──

    async def scan(self, **kwargs: Any) -> ScannerResult:
        scan_type = kwargs.get("scan_type", "prompt")

        if scan_type == "prompt":
            text = kwargs["text"]
            return await asyncio.to_thread(self._scan_prompt_sync, text)
        elif scan_type == "skills":
            path = kwargs["path"]
            recursive = kwargs.get("recursive", True)
            return await self._scan_skills(path, recursive)
        elif scan_type == "mcp":
            target = kwargs["target"]
            token = kwargs.get("token")
            return await self._scan_mcp(target, token)
        else:
            return ScannerResult(
                scanner_name=self.name,
                is_safe=True,
                findings=[],
                error=f"不支持的扫描类型: {scan_type}",
            )
