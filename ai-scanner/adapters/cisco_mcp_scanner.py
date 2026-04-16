"""Cisco MCP Scanner 适配器。"""
import time
from contextlib import suppress
from typing import Any

from adapters.base import BaseScannerAdapter
from models import ScanCategory, ScannerResult, SeverityLevel, UnifiedFinding
import config


class CiscoMCPScannerAdapter(BaseScannerAdapter):
    name = "cisco_mcp"
    description = "Cisco MCP Scanner（YARA + LLM + 行为分析，扫描 MCP Server 工具/提示/资源）"
    categories = [ScanCategory.MCP]

    def __init__(self):
        self._available = False
        try:
            from mcpscanner import Scanner, Config  # noqa: F401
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

    def _build_config(self):
        from mcpscanner import Config as MCPConfig
        kwargs = {}
        if config.LLM_API_KEY:
            kwargs["llm_provider_api_key"] = config.LLM_API_KEY
        resolved_model = self._resolve_llm_model()
        if resolved_model:
            kwargs["llm_model"] = resolved_model
        if config.LLM_BASE_URL:
            kwargs["llm_base_url"] = config.LLM_BASE_URL
        if config.LLM_API_VERSION:
            kwargs["llm_api_version"] = config.LLM_API_VERSION
        if config.AI_DEFENSE_API_KEY:
            kwargs["api_key"] = config.AI_DEFENSE_API_KEY
        if config.AI_DEFENSE_ENDPOINT:
            kwargs["endpoint_url"] = config.AI_DEFENSE_ENDPOINT
        return MCPConfig(**kwargs)

    def _resolve_analyzers(self, analyzers: list[str] | None, analyzer_enum_cls) -> list[Any]:
        """解析底层 mcp-scanner 分析器列表。

        - 显式传入时：按用户指定解析，忽略无效值
        - 未传入时：默认启用 YARA；若已配置 LLM，再额外启用 LLM
        """
        analyzer_enums: list[Any] = []

        if analyzers:
            for name in analyzers:
                if not isinstance(name, str):
                    continue
                with suppress(ValueError):
                    analyzer_enums.append(analyzer_enum_cls(name.lower()))
        else:
            analyzer_enums.append(analyzer_enum_cls.YARA)
            if config.LLM_API_KEY:
                with suppress(AttributeError):
                    analyzer_enums.append(analyzer_enum_cls.LLM)

        deduped: list[Any] = []
        for analyzer in analyzer_enums:
            if analyzer not in deduped:
                deduped.append(analyzer)
        return deduped

    def _build_auth_headers(self, remote_auth: Any) -> dict[str, str]:
        """从 MCPRemoteAuthRequest 对象构造 HTTP 鉴权头字典。

        安全约束：本方法仅用于传递给底层扫描器，不得将返回值写入日志、
        request_meta、数据库或错误响应。
        """
        headers: dict[str, str] = {}
        if remote_auth is None:
            return headers
        auth_type = getattr(remote_auth, "auth_type", "none")
        if auth_type == "bearer":
            token = getattr(remote_auth, "bearer_token", None)
            if token:
                headers["Authorization"] = f"Bearer {token}"
        elif auth_type == "apikey":
            key = getattr(remote_auth, "api_key", None)
            header_name = getattr(remote_auth, "api_key_header", None)
            if key and header_name:
                headers[header_name] = key
        custom = getattr(remote_auth, "custom_headers", None)
        if custom:
            headers.update(custom)
        return headers

    async def _scan_remote(
        self,
        server_url: str,
        scan_tools: bool = True,
        scan_prompts: bool = True,
        scan_resources: bool = True,
        analyzers: list[str] | None = None,
        remote_auth: Any = None,
    ) -> ScannerResult:
        from mcpscanner import Scanner
        from mcpscanner.core.models import AnalyzerEnum

        start = time.time()
        findings: list[UnifiedFinding] = []
        auth_headers = self._build_auth_headers(remote_auth)

        try:
            scanner = Scanner(self._build_config())

            # 确定使用的分析器
            analyzer_enums = self._resolve_analyzers(analyzers, AnalyzerEnum)

            all_results = []
            if scan_tools:
                scan_kwargs: dict[str, Any] = {"analyzers": analyzer_enums}
                if auth_headers:
                    scan_kwargs["http_headers"] = auth_headers
                results = await scanner.scan_remote_server_tools(server_url, **scan_kwargs)
                all_results.extend(results)

            if scan_prompts:
                try:
                    scan_kwargs = {"analyzers": analyzer_enums}
                    if auth_headers:
                        scan_kwargs["http_headers"] = auth_headers
                    results = await scanner.scan_remote_server_prompts(server_url, **scan_kwargs)
                    all_results.extend(results)
                except Exception:
                    pass

            if scan_resources:
                try:
                    scan_kwargs = {"analyzers": analyzer_enums}
                    if auth_headers:
                        scan_kwargs["http_headers"] = auth_headers
                    results = await scanner.scan_remote_server_resources(server_url, **scan_kwargs)
                    all_results.extend(results)
                except Exception:
                    pass

        except Exception as e:
            return ScannerResult(
                scanner_name=self.name,
                is_safe=True,
                findings=[],
                duration_ms=round((time.time() - start) * 1000, 1),
                error=str(e),
            )

        severity_map = {
            "critical": SeverityLevel.CRITICAL,
            "high": SeverityLevel.HIGH,
            "medium": SeverityLevel.MEDIUM,
            "low": SeverityLevel.LOW,
            "info": SeverityLevel.INFO,
        }

        all_safe = True
        for result in all_results:
            if not getattr(result, "is_safe", True):
                all_safe = False
            for sf in getattr(result, "findings", []):
                sev = str(getattr(sf, "severity", "medium")).lower()
                findings.append(UnifiedFinding(
                    severity=severity_map.get(sev, SeverityLevel.MEDIUM),
                    category=getattr(sf, "threat_category", "mcp_threat"),
                    title=getattr(sf, "summary", "MCP Security Finding"),
                    description=getattr(sf, "summary", ""),
                    source_scanner=self.name,
                    metadata=getattr(sf, "details", {}),
                ))

        return ScannerResult(
            scanner_name=self.name,
            is_safe=all_safe,
            findings=findings,
            duration_ms=round((time.time() - start) * 1000, 1),
        )

    async def scan(self, **kwargs: Any) -> ScannerResult:
        server_url = kwargs["server_url"]
        return await self._scan_remote(
            server_url=server_url,
            scan_tools=kwargs.get("scan_tools", True),
            scan_prompts=kwargs.get("scan_prompts", True),
            scan_resources=kwargs.get("scan_resources", True),
            analyzers=kwargs.get("analyzers"),
            remote_auth=kwargs.get("remote_auth"),
        )
