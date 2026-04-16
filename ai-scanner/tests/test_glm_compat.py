"""GLM OpenAI-compatible integration contract tests."""

from __future__ import annotations

import os
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import path_setup

path_setup.setup()


@pytest.mark.full_regression
@pytest.mark.asyncio
async def test_skill_scanner_glm_flashx_uses_json_object_response_format():
    from skill_scanner.core.analyzers.llm_provider_config import ProviderConfig
    from skill_scanner.core.analyzers.llm_request_handler import LLMRequestHandler

    captured: dict[str, object] = {}

    async def _fake_acompletion(**kwargs):
        captured.update(kwargs)

        class _Message:
            content = "{\"findings\": []}"

        class _Choice:
            message = _Message()

        class _Response:
            choices = [_Choice()]

        return _Response()

    provider = ProviderConfig(
        model="openai/glm-4-flashx-250414",
        api_key="glm-key",
        base_url="https://open.bigmodel.cn/api/paas/v4/",
    )

    handler = LLMRequestHandler(provider_config=provider, max_tokens=256, timeout=30)

    with patch("skill_scanner.core.analyzers.llm_request_handler.acompletion", _fake_acompletion):
        content = await handler.make_request(
            [
                {"role": "system", "content": "Return JSON only."},
                {"role": "user", "content": "Respond with an empty findings list."},
            ],
            context="glm-flashx-json-object",
        )

    assert content == "{\"findings\": []}"
    assert captured["model"] == "openai/glm-4-flashx-250414"
    assert captured["response_format"] == {"type": "json_object"}
