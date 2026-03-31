"""pytest 配置：自定义 marker 注册，定义回归分层执行口径。

## 回归分层说明

### 快速回归集（fast_regression）
适合每次 commit 后、日常改动后快速验证。
执行命令：
    pytest -m fast_regression

包含：
- 每类接口（Prompt / Skills / MCP）各至少 1 个 testdata 样本
- 1 个 ZIP 安全样本
- 1 个 URL 安全样本
- 1 个鉴权拒绝样本
- 1 个错误结构验证样本
- 1 个 legacy 不误伤验证样本

### 完整回归集（full_regression）
适合交付前、较大改动后（任务系统、安全治理、模型变更、引擎升级）执行。
执行命令：
    pytest -m full_regression
    或
    pytest tests/  （不指定 marker，跑全量）

包含：
- 全部 testdata/prompts/* 样本
- 全部 testdata/skills/* 样本
- 全部 testdata/mcp/* 样本
- 所有契约测试（请求校验、响应结构、错误码）
- 所有安全治理专项测试
- 所有查询接口测试
- 所有鉴权测试

### 无 marker 的测试
默认也会在全量运行中执行，相当于完整回归集的一部分。
建议在 CI 中始终跑：pytest tests/
"""
import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "fast_regression: 快速回归集，适合日常改动后快速验证，每次 commit 后应通过",
    )
    config.addinivalue_line(
        "markers",
        "full_regression: 完整回归集，适合交付前或较大改动后执行",
    )
