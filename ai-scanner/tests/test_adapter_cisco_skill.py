"""cisco_skill_scanner 适配器契约测试。"""

from __future__ import annotations

import os
import sys
import types
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import path_setup

path_setup.setup()


class _StubScanResult:
    def __init__(self):
        self.findings = []
        self.is_safe = True


class _StubSkillScanner:
    def __init__(self, analyzers=None, policy=None):
        self.analyzers = analyzers
        self.policy = policy

    def scan_skill(self, skill_path):
        return _StubScanResult()


class _StubScanPolicy:
    @classmethod
    def default(cls):
        return "default-policy"


def test_use_llm_builds_skill_scanner_llm_analyzers():
    from adapters.cisco_skill_scanner import CiscoSkillScannerAdapter

    scanner_mod = types.ModuleType("skill_scanner")
    scanner_mod.SkillScanner = _StubSkillScanner

    factory_mod = types.ModuleType("skill_scanner.core.analyzer_factory")
    factory_mod.build_analyzers = MagicMock(return_value=["static", "llm"])

    policy_mod = types.ModuleType("skill_scanner.core.scan_policy")
    policy_mod.ScanPolicy = _StubScanPolicy

    adapter = CiscoSkillScannerAdapter.__new__(CiscoSkillScannerAdapter)
    adapter._available = True

    with patch.dict(
        "sys.modules",
        {
            "skill_scanner": scanner_mod,
            "skill_scanner.core": types.ModuleType("skill_scanner.core"),
            "skill_scanner.core.analyzer_factory": factory_mod,
            "skill_scanner.core.scan_policy": policy_mod,
        },
    ), patch("adapters.cisco_skill_scanner.config.LLM_API_KEY", "llm-key"), patch(
        "adapters.cisco_skill_scanner.config.LLM_MODEL", "anthropic/claude-test"
    ), patch(
        "adapters.cisco_skill_scanner.config.LLM_BASE_URL", "https://llm.gateway"
    ), patch(
        "adapters.cisco_skill_scanner.config.LLM_API_VERSION", "2025-01-01"
    ):
        result = adapter._scan_sync("/tmp/skill", use_llm=True)

    assert result.error is None
    factory_mod.build_analyzers.assert_called_once_with(
        "default-policy",
        use_behavioral=True,
        use_llm=True,
        llm_model="anthropic/claude-test",
        llm_api_key="llm-key",
        llm_base_url="https://llm.gateway",
        llm_api_version="2025-01-01",
    )


def test_use_llm_normalizes_openai_compatible_model_name():
    from adapters.cisco_skill_scanner import CiscoSkillScannerAdapter

    scanner_mod = types.ModuleType("skill_scanner")
    scanner_mod.SkillScanner = _StubSkillScanner

    factory_mod = types.ModuleType("skill_scanner.core.analyzer_factory")
    factory_mod.build_analyzers = MagicMock(return_value=["static", "llm"])

    policy_mod = types.ModuleType("skill_scanner.core.scan_policy")
    policy_mod.ScanPolicy = _StubScanPolicy

    adapter = CiscoSkillScannerAdapter.__new__(CiscoSkillScannerAdapter)
    adapter._available = True

    with patch.dict(
        "sys.modules",
        {
            "skill_scanner": scanner_mod,
            "skill_scanner.core": types.ModuleType("skill_scanner.core"),
            "skill_scanner.core.analyzer_factory": factory_mod,
            "skill_scanner.core.scan_policy": policy_mod,
        },
    ), patch("adapters.cisco_skill_scanner.config.LLM_API_KEY", "llm-key"), patch(
        "adapters.cisco_skill_scanner.config.LLM_MODEL", "glm-4-flashx-250414"
    ), patch(
        "adapters.cisco_skill_scanner.config.LLM_BASE_URL",
        "https://open.bigmodel.cn/api/paas/v4/",
    ), patch(
        "adapters.cisco_skill_scanner.config.LLM_EVALUATOR", "openai"
    ), patch(
        "adapters.cisco_skill_scanner.config.LLM_API_VERSION", ""
    ):
        result = adapter._scan_sync("/tmp/skill", use_llm=True)

    assert result.error is None
    assert factory_mod.build_analyzers.call_args.kwargs["llm_model"] == (
        "openai/glm-4-flashx-250414"
    )
