# Phase 01 / 1.7 Codex 复审意见

## 1. 复审结论

本轮针对 `1.7 - 测试与回归基线` 的修正复审已完成，当前结论为：`复审通过`。

本次复审确认：
- `fast_regression` 已明确包含 Prompt / Skills / MCP 代表样本，以及鉴权拒绝、错误结构、legacy 不误伤、URL 安全、ZIP 样本
- `full_regression` 已补齐到当前文档定义的分层回归子集，覆盖鉴权、URL 安全、查询接口与本轮新增的 Prompt / MCP 样本回归
- `pytest tests/` 仍保留为唯一真正意义上的全量完整回归命令，这一点与 `conftest.py` 的说明一致

## 2. 本轮复审范围

本轮复审聚焦 Claude 针对上轮意见的修正提交：
- `ai-scanner/tests/test_router_v1_mcp.py`
- `ai-scanner/tests/test_router_v1_scans.py`
- `ai-scanner/tests/test_auth_v1.py`

同时复核以下口径文件是否仍然自洽：
- `ai-scanner/tests/conftest.py`
- `ai-scanner/tests/test_regression_v1_prompt_samples.py`
- `ai-scanner/tests/test_regression_v1_mcp_samples.py`
- `ai-scanner/tests/test_router_v1_skills.py`

对应 code commit：
- `e43af0b` `test(phase-1.7): 补齐 fast/full_regression marker，使口径与 conftest 一致`

## 3. 复审结果

### 3.1 URL 安全专项已纳入分层回归

`test_router_v1_mcp.py` 已将 URL 安全专项测试补入 marker 体系：
- 1 个代表性 URL 安全样本同时纳入 `fast_regression` 与 `full_regression`
- 其余 URL / SSRF / 私网拦截 / DNS 失败 / 公网放行场景纳入 `full_regression`

对应位置：
- `ai-scanner/tests/test_router_v1_mcp.py:499-713`

这解决了上轮复审中“`fast_regression` 未实际覆盖 URL 安全代表样本、`full_regression` 未覆盖 URL 安全专项”的问题。

### 3.2 查询接口已纳入 `full_regression`

`test_router_v1_scans.py` 中 `GET /v1/scans/{id}` 与 `GET /v1/scans/{id}/result` 的核心查询用例已全部纳入 `full_regression`。

对应位置：
- `ai-scanner/tests/test_router_v1_scans.py:108-251`

这解决了上轮复审中“查询接口测试未进入分层回归集合”的问题。

### 3.3 鉴权路径已补齐 `full_regression`

`test_auth_v1.py` 中先前未打标的鉴权路径已经补齐 `full_regression`，覆盖：
- 缺少 key
- 无效 key
- 合法 key 放行
- 鉴权关闭
- 错误结构与 request_id
- legacy 不误伤
- startup fail-fast

对应位置：
- `ai-scanner/tests/test_auth_v1.py:146-484`

这解决了上轮复审中“`full_regression` 文档口径覆盖所有鉴权测试，但实际 marker 只覆盖少数代表点”的问题。

### 3.4 当前口径已自洽

经复核，`conftest.py` 当前口径与测试体系已经能够对齐理解：
- `fast_regression` 是日常快速回归子集
- `full_regression` 是更大的命名回归子集
- `pytest tests/` 才是唯一真正意义上的全量完整回归

对应位置：
- `ai-scanner/tests/conftest.py:4-16`

这一点与 Claude 的汇报一致，也与当前 marker 分布一致。

## 4. 验证记录

本轮复审额外做了 marker 收敛核对：
- `fast_regression` 当前共收敛到 12 个测试用例
- `full_regression` 当前共收敛到 77 个测试用例

通过 `--collect-only` 复核到的结果为：
- `python -m pytest -m fast_regression --collect-only -q` -> `12/295 tests collected (283 deselected)`
- `python -m pytest -m full_regression --collect-only -q` -> `77/295 tests collected (218 deselected)`

说明当前 marker 结构与 Claude 汇报的分层口径一致。

## 5. 残留风险与非阻塞项

以下仍为非阻塞项，不影响 1.7 通过：
- `asyncio.get_event_loop()` 相关 `DeprecationWarning` 仍存在
- `@app.on_event("startup")` 的废弃提示仍存在
- 这些问题属于后续基础设施演进或技术债清理，不属于本轮 1.7 阻塞项

## 6. 当前状态建议

建议当前 `1.7` 状态更新为：
- 推进状态：`done`
- 流程状态：`reviewed`

建议下一步由 Codex 推进：
- 更新阶段文档状态
- 将活跃工作切换到下一子阶段
