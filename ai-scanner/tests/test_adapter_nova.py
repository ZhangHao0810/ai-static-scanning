"""nova 适配器与包装层的契约测试。"""

from __future__ import annotations

import os
import sys
import types
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import path_setup

path_setup.setup()


def test_scan_prompt_sync_passes_base_url_to_nova_evaluator():
    from adapters.nova_proximity import NovaProximityAdapter

    captured: dict[str, object] = {}

    class _StubNovaEvaluator:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def evaluate_prompt(self, text):
            return {"matched": False, "matched_rules": [], "per_rule_keywords": {}}

    adapter = NovaProximityAdapter.__new__(NovaProximityAdapter)
    adapter._available = True

    with patch.dict(
        "sys.modules",
        {
            "lib": types.ModuleType("lib"),
            "lib.nova_evaluator_lib": types.SimpleNamespace(NovaEvaluator=_StubNovaEvaluator),
        },
    ), patch("adapters.nova_proximity.config.LLM_API_KEY", "glm-key"), patch(
        "adapters.nova_proximity.config.LLM_BASE_URL",
        "https://open.bigmodel.cn/api/paas/v4/",
    ), patch(
        "adapters.nova_proximity.config.LLM_MODEL", "glm-4-flashx-250414"
    ), patch(
        "adapters.nova_proximity.config.LLM_EVALUATOR", "openai"
    ), patch(
        "adapters.nova_proximity.config.NOVA_SKILL_RULES", "/tmp/skill_rules.nov"
    ):
        result = adapter._scan_prompt_sync("hello")

    assert result.error is None
    assert captured["base_url"] == "https://open.bigmodel.cn/api/paas/v4/"
    assert captured["model"] == "glm-4-flashx-250414"
    assert captured["evaluator_type"] == "openai"


def test_nova_evaluator_normalizes_openai_compatible_base_url():
    from lib.nova_evaluator_lib import NovaEvaluator

    class _StubRule:
        name = "RuleA"

    class _StubParser:
        def parse(self, content):
            return _StubRule()

    class _StubMatcher:
        def __init__(self, rule, llm_evaluator=None):
            self.rule = rule
            self.llm_evaluator = llm_evaluator

    class _StubOpenAIEvaluator:
        def __init__(self, api_key=None, model=None):
            self.api_key = api_key
            self.model = model
            self.base_url = "https://api.openai.com/v1/chat/completions"

    fake_rule_text = "rule RuleA { condition: true }"

    with patch("lib.nova_evaluator_lib.NovaParser", return_value=_StubParser()), patch(
        "lib.nova_evaluator_lib.NovaMatcher", _StubMatcher
    ), patch(
        "lib.nova_evaluator_lib.OpenAIEvaluator", _StubOpenAIEvaluator
    ), patch(
        "builtins.open"
    ) as mock_open:
        mock_open.return_value.__enter__.return_value.read.return_value = fake_rule_text

        evaluator = NovaEvaluator(
            rule_file_path="/tmp/rules.nov",
            evaluator_type="openai",
            model="glm-4-flashx-250414",
            api_key="glm-key",
            base_url="https://open.bigmodel.cn/api/paas/v4/",
        )

    matcher_info = evaluator.matchers[0]
    assert matcher_info["matcher"].llm_evaluator.base_url == (
        "https://open.bigmodel.cn/api/paas/v4/chat/completions"
    )
