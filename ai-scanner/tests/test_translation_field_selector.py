"""字段白名单选择器测试。"""

from __future__ import annotations
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from translation.field_selector import FieldSelector


class TestFieldSelector:
    """测试字段白名单选择器。"""

    def test_phase1_whitelist_enabled_by_default(self):
        """测试第一阶段白名单默认启用。"""
        selector = FieldSelector()

        # 第一阶段字段应该在白名单内
        assert selector.is_translatable_field("title")
        assert selector.is_translatable_field("description")
        assert selector.is_translatable_field("remediation")

    def test_phase2_whitelist_disabled_by_default(self):
        """测试第二阶段白名单默认禁用。"""
        selector = FieldSelector()

        # metadata 字段默认不在白名单内
        assert not selector.is_translatable_field("metadata.threat_type")
        assert not selector.is_translatable_field("metadata.classification")
        assert not selector.is_translatable_field("metadata.description")
        assert not selector.is_translatable_field("metadata.reason")
        assert not selector.is_translatable_field("metadata.summary")

    def test_phase2_whitelist_can_be_enabled(self):
        """测试第二阶段白名单可以启用。"""
        selector = FieldSelector(enable_metadata_fields=True)

        # metadata 字段应该在白名单内
        assert selector.is_translatable_field("metadata.threat_type")
        assert selector.is_translatable_field("metadata.classification")
        assert selector.is_translatable_field("metadata.description")
        assert selector.is_translatable_field("metadata.reason")
        assert selector.is_translatable_field("metadata.summary")

        # 第一阶段字段仍然在白名单内
        assert selector.is_translatable_field("title")
        assert selector.is_translatable_field("description")
        assert selector.is_translatable_field("remediation")

    def test_forbidden_fields_always_rejected(self):
        """测试禁止翻译的字段始终被拒绝。"""
        selector = FieldSelector(enable_metadata_fields=True)

        # 这些字段永远不应该在白名单内
        assert not selector.is_translatable_field("category")
        assert not selector.is_translatable_field("evidence.snippet")
        assert not selector.is_translatable_field("evidence.matched_rule")
        assert not selector.is_translatable_field("raw_results")
        assert not selector.is_translatable_field("summary")
        assert not selector.is_translatable_field("engine")
        assert not selector.is_translatable_field("severity")
        assert not selector.is_translatable_field("location.file_path")

    def test_get_whitelist(self):
        """测试获取白名单。"""
        selector1 = FieldSelector()
        whitelist1 = selector1.get_whitelist()
        assert "title" in whitelist1
        assert "description" in whitelist1
        assert "remediation" in whitelist1
        assert "metadata.description" not in whitelist1

        selector2 = FieldSelector(enable_metadata_fields=True)
        whitelist2 = selector2.get_whitelist()
        assert "title" in whitelist2
        assert "metadata.description" in whitelist2
        assert len(whitelist2) > len(whitelist1)

    def test_whitelist_immutability(self):
        """测试白名单不可变性。"""
        selector = FieldSelector()
        whitelist = selector.get_whitelist()

        # 修改返回的白名单不应影响内部状态
        whitelist.add("fake_field")
        assert not selector.is_translatable_field("fake_field")
