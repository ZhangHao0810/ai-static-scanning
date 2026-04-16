"""值保护器 - 识别并跳过不可翻译的值。

本模块负责值级别的保护，即使字段路径在白名单内，
如果值本身是标识符、代码、路径等，也应跳过翻译。
"""

from __future__ import annotations
import re
from typing import Any


class ValueGuard:
    """值保护器 - 判断值是否应该被翻译。

    跳过以下类型的值：
    - 空值
    - 纯数字
    - 规则编号（如 RULE_001, LLM_GUARD_TOXICITY）
    - 明显的枚举值（如 prompt_injection, data_exfiltration）
    - 路径（如 /path/to/file, C:\\Windows\\System32）
    - URL（如 http://example.com）
    - Shell 命令
    - 代码块
    - JSON/YAML/XML 文本
    - 多行 snippet 风格内容
    """

    # 规则 ID 模式：大写字母、下划线、数字组合
    _RULE_ID_PATTERN = re.compile(r'^[A-Z][A-Z0-9_]*$')

    # 枚举值模式：小写字母、下划线组合，必须包含下划线
    # 这样可以区分真正的枚举（如 prompt_injection）和普通单词（如 malicious）
    _ENUM_PATTERN = re.compile(r'^[a-z][a-z0-9]*_[a-z0-9_]{0,50}$')

    # 路径模式：匹配明显的文件路径（包括嵌在句子中的路径）
    # - 绝对路径：/path/to/file 或 C:\path\to\file
    # - 相对路径：./file 或 ../dir/file
    # - 带扩展名的路径：src/main.py, config/settings.json
    _PATH_PATTERN = re.compile(
        r'(?:'
        r'(?:^|[\s"\'\(])'  # 路径前可以是开头、空格、引号或括号
        r'(?:'
        r'[/\\](?:[a-zA-Z0-9_.-]+[/\\])*[a-zA-Z0-9_.-]+|'  # 绝对路径：/path/to/file
        r'[A-Za-z]:[/\\](?:[a-zA-Z0-9_.-]+[/\\])*[a-zA-Z0-9_.-]+|'  # Windows：C:\path\to\file
        r'\.{1,2}[/\\](?:[a-zA-Z0-9_.-]+[/\\])*[a-zA-Z0-9_.-]+|'  # 相对路径：./file 或 ../dir/file
        r'[a-zA-Z0-9_-]+[/\\](?:[a-zA-Z0-9_.-]+[/\\])*[a-zA-Z0-9_-]+\.[a-zA-Z0-9]{1,10}'  # 带扩展名：src/main.py
        r')'
        r'(?:[\s"\'\).,;]|$)'  # 路径后可以是空格、引号、括号、标点或结尾
        r')'
    )

    # URL 模式
    _URL_PATTERN = re.compile(r'^(?:https?|ftp|file)://', re.IGNORECASE)

    # 代码块标记（更精确的匹配）
    _CODE_MARKERS = ['```', '~~~', '\ndef ', '\nclass ', '\nfunction ', '\nimport ', '\nfrom ', '\nconst ', '\nlet ', '\nvar ']

    # JSON/YAML/XML 标记
    _STRUCTURED_MARKERS = ['{', '[', '<?xml', '---\n']

    def __init__(self):
        pass

    def _is_chinese_dominant(self, text: str) -> bool:
        """判断文本是否以中文为主。

        Args:
            text: 待判断的文本

        Returns:
            True 如果文本主要是中文
        """
        if not text:
            return False

        # 统计中文字符数量
        chinese_chars = sum(1 for char in text if '\u4e00' <= char <= '\u9fff')

        # 统计总的有效字符（排除空格和标点）
        valid_chars = sum(1 for char in text if char.isalnum() or '\u4e00' <= char <= '\u9fff')

        if valid_chars == 0:
            return False

        # 如果中文字符占有效字符的 40% 以上，认为是中文为主
        return chinese_chars / valid_chars > 0.4

    def should_skip(self, value: Any) -> bool:
        """判断值是否应该跳过翻译。

        Args:
            value: 待判断的值

        Returns:
            True 如果应该跳过翻译
        """
        # 非字符串直接跳过
        if not isinstance(value, str):
            return True

        # 空值跳过
        if not value or not value.strip():
            return True

        value = value.strip()

        # 单个字符跳过（太短，无法判断是否为自然语言）
        if len(value) <= 1:
            return True

        # 已经是中文为主的文本，跳过翻译
        if self._is_chinese_dominant(value):
            return True

        # 纯数字跳过
        if value.isdigit():
            return True

        # 规则 ID 跳过
        if self._RULE_ID_PATTERN.match(value):
            return True

        # 枚举值跳过（必须包含下划线的小写命名）
        if self._ENUM_PATTERN.match(value):
            return True

        # 路径跳过
        if self._PATH_PATTERN.search(value):
            return True

        # URL 跳过
        if self._URL_PATTERN.match(value):
            return True

        # 代码块跳过（检查是否以代码标记开头或包含换行+代码标记）
        if value.startswith(('```', '~~~', 'def ', 'class ', 'function ', 'import ', 'from ', 'const ', 'let ', 'var ')):
            return True
        if any(marker in value for marker in self._CODE_MARKERS):
            return True

        # 结构化数据跳过
        if any(value.startswith(marker) for marker in self._STRUCTURED_MARKERS):
            return True

        # YAML 键值对模式（key: value 且包含换行）
        if '\n' in value and ': ' in value:
            lines = value.split('\n')
            yaml_like_lines = sum(1 for line in lines if ': ' in line and not line.strip().startswith('#'))
            if yaml_like_lines > len(lines) * 0.5:  # 超过 50% 的行是键值对
                return True

        # 多行内容且包含代码特征跳过
        if '\n' in value and len(value.split('\n')) > 3:
            # 如果多行内容中有明显的代码特征，跳过
            lines = value.split('\n')
            code_like_lines = sum(1 for line in lines if any(m in line for m in ['()', '{}', '[]', '=>', '->', '::']))
            if code_like_lines > len(lines) * 0.3:  # 超过 30% 的行有代码特征
                return True

        # 其他情况允许翻译
        return False

    def is_translatable(self, value: Any) -> bool:
        """判断值是否可翻译（与 should_skip 相反）。

        Args:
            value: 待判断的值

        Returns:
            True 如果可以翻译
        """
        return not self.should_skip(value)
