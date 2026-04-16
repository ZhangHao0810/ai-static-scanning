"""值保护器测试。"""

from __future__ import annotations
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from translation.value_guard import ValueGuard


class TestValueGuard:
    """测试值保护器。"""

    def test_skip_empty_values(self):
        """测试跳过空值。"""
        guard = ValueGuard()

        assert guard.should_skip("")
        assert guard.should_skip("   ")
        assert guard.should_skip("\n\t")
        assert guard.should_skip(None)

    def test_skip_non_string_values(self):
        """测试跳过非字符串值。"""
        guard = ValueGuard()

        assert guard.should_skip(123)
        assert guard.should_skip(45.67)
        assert guard.should_skip(True)
        assert guard.should_skip([])
        assert guard.should_skip({})

    def test_skip_pure_numbers(self):
        """测试跳过纯数字。"""
        guard = ValueGuard()

        assert guard.should_skip("123")
        assert guard.should_skip("0")
        assert guard.should_skip("999999")

    def test_skip_rule_ids(self):
        """测试跳过规则 ID。"""
        guard = ValueGuard()

        assert guard.should_skip("RULE_001")
        assert guard.should_skip("LLM_GUARD_TOXICITY")
        assert guard.should_skip("PROMPT_INJECTION_001")
        assert guard.should_skip("NOVA_RULE_MATCH")
        assert guard.should_skip("CVE_2024_1234")

    def test_skip_enum_values(self):
        """测试跳过枚举值。"""
        guard = ValueGuard()

        # 包含下划线的枚举值应该跳过
        assert guard.should_skip("prompt_injection")
        assert guard.should_skip("data_exfiltration")
        assert guard.should_skip("command_injection")
        assert guard.should_skip("hardcoded_secrets")
        assert guard.should_skip("nova_rule_match")

        # 普通英文单词不应该被误判为枚举（用于 metadata 字段）
        assert not guard.should_skip("malicious")
        assert not guard.should_skip("benign")
        assert not guard.should_skip("suspicious")
        assert not guard.should_skip("critical")
        assert not guard.should_skip("safe")

    def test_skip_paths(self):
        """测试跳过路径。"""
        guard = ValueGuard()

        # Unix 绝对路径
        assert guard.should_skip("/usr/bin/python")
        assert guard.should_skip("/home/user/file.txt")
        assert guard.should_skip("/etc/passwd")

        # 相对路径（以 ./ 或 ../ 开头）
        assert guard.should_skip("./relative/path")
        assert guard.should_skip("../parent/dir")
        assert guard.should_skip("./config.json")

        # Windows 路径
        assert guard.should_skip("C:\\Windows\\System32")
        assert guard.should_skip("D:\\Users\\file.txt")

        # 单层路径（包含文件扩展名）
        assert guard.should_skip("src/main.py")
        assert guard.should_skip("config/settings.json")
        assert guard.should_skip("app/index.js")
        assert guard.should_skip("data/test.csv")

        # 多层路径
        assert guard.should_skip("src/main/app.py")
        assert guard.should_skip("config/settings/prod.json")

        # 自然语言描述（不应该被误判为路径）
        assert not guard.should_skip("Reading sensitive files from system directory")
        assert not guard.should_skip("HTTP POST to external server")
        assert not guard.should_skip("Use of eval function detected")
        assert not guard.should_skip("API key found in environment variables")
        assert not guard.should_skip("The application reads files and processes data")

        # 包含路径的句子应该被跳过（路径嵌在句子中）
        assert guard.should_skip("Check the src/main.py file for errors")
        assert guard.should_skip("The issue is in /etc/passwd access")
        assert guard.should_skip("Reading from C:\\Windows\\System32\\config.ini failed")
        assert guard.should_skip("Please review ./config/settings.json for details")

    def test_skip_urls(self):
        """测试跳过 URL。"""
        guard = ValueGuard()

        assert guard.should_skip("http://example.com")
        assert guard.should_skip("https://api.example.com/v1/endpoint")
        assert guard.should_skip("ftp://ftp.example.com/file.zip")
        assert guard.should_skip("file:///path/to/file")

    def test_skip_code_blocks(self):
        """测试跳过代码块。"""
        guard = ValueGuard()

        assert guard.should_skip("```python\nprint('hello')\n```")
        assert guard.should_skip("def function():\n    pass")
        assert guard.should_skip("class MyClass:\n    pass")
        assert guard.should_skip("import os\nimport sys")
        assert guard.should_skip("const x = 10;")
        assert guard.should_skip("let y = 20;")
        assert guard.should_skip("function test() { return true; }")

    def test_skip_structured_data(self):
        """测试跳过结构化数据。"""
        guard = ValueGuard()

        # JSON
        assert guard.should_skip('{"key": "value"}')
        assert guard.should_skip('[1, 2, 3]')

        # YAML
        assert guard.should_skip('---\nkey: value')
        assert guard.should_skip('name: test\nvalue: 123\nother: 456')

        # XML
        assert guard.should_skip('<?xml version="1.0"?>')

        # 单行键值对允许翻译（可能是描述）
        assert not guard.should_skip('name: test')

    def test_skip_multiline_code_like_content(self):
        """测试跳过多行代码风格内容。"""
        guard = ValueGuard()

        snippet = """
        function authenticate(user) {
            if (user.token) {
                return validateToken(user.token);
            }
            return false;
        }
        """
        assert guard.should_skip(snippet)

        snippet2 = """
        const config = {
            apiKey: 'xxx',
            endpoint: 'https://api.example.com',
            timeout: 5000
        };
        """
        assert guard.should_skip(snippet2)

    def test_allow_natural_language(self):
        """测试允许自然语言。"""
        guard = ValueGuard()

        # 英文自然语言
        assert not guard.should_skip("Prompt injection risk detected")
        assert not guard.should_skip("The prompt asks the model to ignore previous instructions.")
        assert not guard.should_skip("Avoid using user input directly in prompts without validation.")

        # 中文自然语言会被跳过（因为已经是中文，无需翻译）
        # 这是正确的行为，在 test_skip_chinese_text 中测试

        # 混合语言（英文为主）
        assert not guard.should_skip("This is a security risk")

    def test_allow_short_technical_descriptions(self):
        """测试允许包含技术术语的短描述。"""
        guard = ValueGuard()

        # 包含技术术语但仍是自然语言描述
        assert not guard.should_skip("HTTP POST to external server")
        assert not guard.should_skip("Use of eval function detected")
        assert not guard.should_skip("Reading sensitive files from system directory")
        assert not guard.should_skip("API key found in environment variables")

        # 包含括号但不是代码的描述
        assert not guard.should_skip("The function (eval) is dangerous")

    def test_is_translatable_inverse(self):
        """测试 is_translatable 与 should_skip 互为反义。"""
        guard = ValueGuard()

        test_values = [
            "Normal text",
            "RULE_001",
            "/path/to/file",
            "http://example.com",
            "prompt_injection",
            "",
            123,
        ]

        for value in test_values:
            assert guard.is_translatable(value) == (not guard.should_skip(value))

    def test_edge_cases(self):
        """测试边界情况。"""
        guard = ValueGuard()

        # 单个字符跳过（太短，无法判断）
        assert guard.should_skip("A")
        assert guard.should_skip("")

        # 短句子允许
        assert not guard.should_skip("Risk detected")

        # 长枚举值（超过 50 字符且包含下划线）会被跳过
        long_enum = "a" * 51 + "_" + "b" * 10
        assert guard.should_skip(long_enum)

        # 长字符串但不包含下划线，不会被当成枚举
        long_text = "a" * 100
        assert not guard.should_skip(long_text)

        # 包含空格的枚举值不应该被识别为枚举
        assert not guard.should_skip("not an enum")

        # 数字开头的不是规则 ID
        assert not guard.should_skip("123_RULE")

    def test_skip_chinese_text(self):
        """测试跳过已经是中文的文本。"""
        guard = ValueGuard()

        # 纯中文文本应该跳过
        assert guard.should_skip("检测到提示词注入风险")
        assert guard.should_skip("该提示词试图让模型忽略先前指令")
        assert guard.should_skip("避免在提示词中直接使用用户输入")

        # 中文为主的混合文本应该跳过（中文字符占比 > 40%）
        # "检测到 prompt injection 风险" - 7个中文，17个英文字母
        # 中文占比 = 7 / (7 + 17) = 29% < 40%，不会跳过
        # 调整测试用例
        assert guard.should_skip("检测到严重的 prompt 风险")  # 中文更多

        # 纯英文文本不应该跳过（假设不是其他保护规则拦截的）
        assert not guard.should_skip("Prompt injection risk detected")
        assert not guard.should_skip("The prompt asks the model to ignore instructions")

        # 英文为主的混合文本不应该跳过
        assert not guard.should_skip("Risk detected in user input")

        # 中文占比刚好在边界的情况
        # "风险检测" - 4个中文，中文占比 100% > 40%
        assert guard.should_skip("风险检测")
