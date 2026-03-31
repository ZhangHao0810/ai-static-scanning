# Phase 01 / 1.7 Codex 实施计划：测试与回归基线

本文档由 Codex 编写，作为 `1.7 - 测试与回归基线` 的正式实施计划；Claude 后续仅按本文档实施测试代码与回归基线，不再自行扩张范围或重写方案。

## 0. 前置条件

- `1.1-1.6` 已完成，`/v1/*` 主路径与基础治理能力已落地
- `1.6` 中已补入一批 `/v1` 单元测试，但当前仍偏阶段性补丁，尚未形成稳定回归基线
- 根目录 `testdata/prompts/*`、`testdata/skills/*`、`testdata/mcp/*` 已可作为回归样本资产复用

## 1. 本次交付目标

`1.7` 的目标不是扩 API 能力，而是把当前“已有实现 + 已有零散测试”推进到“可长期回归、可验收、可交付”的测试基线：

- 锁定已落地 `/v1/*` 主路径的契约测试
- 建立最小恶意样本回归集
- 建立 ZIP / URL / 鉴权 / 错误结构的专项回归集
- 写清快速回归与完整回归的执行口径

## 2. 本次范围与非范围

### 2.1 本次要做

- `/v1/scans/prompt` 契约测试收敛
- `/v1/scans/skills` 契约测试收敛
- `/v1/scans/mcp` 契约测试收敛
- `/v1/scans/{id}` 与 `/v1/scans/{id}/result` 回归收敛
- 基于 `testdata/` 的最小样本回归
- 测试执行口径与分层说明补充

### 2.2 本次不做

- 新增 `/v1/engines`
- 新增 `/v1/capabilities`
- 扩展 Prompt / Skills / MCP 新能力面
- 大规模性能压测
- UI 自动化
- legacy `/api/*` 下线与删除

## 3. 当前现状判断

### 3.1 已有基础

当前仓库已经具备：

- `ai-scanner/tests/test_router_v1_prompt.py`
- `ai-scanner/tests/test_router_v1_skills.py`
- `ai-scanner/tests/test_router_v1_mcp.py`
- `ai-scanner/tests/test_router_v1_scans.py`
- `ai-scanner/tests/test_auth_v1.py`

这些测试已经覆盖了部分请求校验、鉴权、安全治理和异常收敛路径。

### 3.2 当前主要缺口

- 还缺少基于 `testdata/` 的 Prompt / MCP 回归样本基线
- 当前测试大多围绕人工构造输入，缺少统一的“快速回归 / 完整回归”执行口径
- `1.6` 阶段补的测试还没有被整理成 `1.7` 的长期基线说明
- 部分验收清单中的更广 API 能力尚未落地，本轮需要明确记录缺口而不是扩张范围补实现

### 3.3 当前结论

`1.7` 的核心不是“继续写更多接口”，而是“为已经落地的接口建立稳定回归护栏”。

## 4. 关键实施决策

### 4.1 只围绕已落地 `/v1/*` 路径收敛测试

本轮测试基线固定围绕以下接口：

- `POST /v1/scans/prompt`
- `POST /v1/scans/skills`
- `POST /v1/scans/mcp`
- `GET /v1/scans/{scan_id}`
- `GET /v1/scans/{scan_id}/result`

不在 `1.7` 顺手新增：

- `/v1/engines`
- `/v1/capabilities`

理由：

- 当前代码尚未落地这两个接口
- `1.7` 的职责是回归收敛，不是接口扩张
- 避免把“测试基线建设”变成“需求新增 + 测试补齐”的混合阶段

### 4.2 样本回归优先复用 `testdata/`

本轮优先复用：

- `testdata/prompts/*`
- `testdata/skills/*`
- `testdata/mcp/*`

只在必要时补最小手工构造样本。

### 4.3 断言优先锁契约，不锁上游逐字输出

本轮测试断言优先锁定：

- HTTP 状态码
- 错误码
- 关键字段存在
- `scan_type`
- `status`
- `result_semantics`
- `engine_results`

避免过度依赖：

- 某个上游 finding 的完整文案
- 原始结果的逐字文本

### 4.4 输出“快速回归”与“完整回归”两套执行口径

`1.7` 要求把测试基线分成两层：

- 快速回归：适合日常改动后快速验证
- 完整回归：适合交付前或较大改动后执行

## 5. 建议改动文件

### 5.1 优先修改

- `ai-scanner/tests/test_router_v1_prompt.py`
- `ai-scanner/tests/test_router_v1_skills.py`
- `ai-scanner/tests/test_router_v1_mcp.py`
- `ai-scanner/tests/test_router_v1_scans.py`
- `ai-scanner/tests/test_auth_v1.py`

### 5.2 允许新增

如确有必要，可新增：

- `ai-scanner/tests/test_regression_v1_prompt_samples.py`
- `ai-scanner/tests/test_regression_v1_skills_samples.py`
- `ai-scanner/tests/test_regression_v1_mcp_samples.py`

是否拆新文件，由 Claude 结合现有测试文件复杂度决定；但要避免把单文件膨胀到难以维护。

### 5.3 文档配套

本轮如需补充说明，优先更新：

- `docs/handoff/Claude-测试与回归样本执行手册.md`
- `docs/handoff/Claude-API服务验收清单.md`

若仅是实现测试代码，可先不改 docs，待 Codex 统一回填。

## 6. 测试口径

### 6.1 Prompt

必须覆盖：

- 正常文本扫描
- 空文本 / 超长文本
- 指定单引擎 / 多引擎
- 引擎超时 / 引擎异常
- 至少 1 个 `testdata/prompts/*` 样本回归

### 6.2 Skills

必须覆盖：

- 合法 ZIP 上传
- 非 ZIP 文件
- ZIP 安全错误
- 异步任务查询
- 至少 1 个 `testdata/skills/*` 样本回归

### 6.3 MCP

必须覆盖：

- remote 模式
- 非法 URL / SSRF 候选路径
- 异步任务查询
- 至少 1 个 `testdata/mcp/*` 样本回归

### 6.4 查询接口

必须覆盖：

- 已完成结果查询
- 未完成任务查询
- 缺失结果数据
- 鉴权与错误结构一致性

### 6.5 安全与治理

必须覆盖：

- `X-API-Key` 拒绝 / 放行
- 顶层 `error` 结构
- `X-Request-ID`
- ZIP 安全
- URL 安全
- legacy `/api/*` 未被误伤

## 7. 实施顺序

建议 Claude 严格按以下顺序实施：

1. 先梳理现有测试文件，识别哪些场景已覆盖、哪些缺口待补
2. 先补 Prompt / Skills / MCP 三类样本回归的最小基线
3. 再补查询接口与安全治理专项回归缺口
4. 再整理快速回归与完整回归的执行口径
5. 最后统一执行测试并汇报结果

## 8. 完成判断

`1.7` 可视为完成，当且仅当：

- 已落地 `/v1/*` 主路径有稳定契约测试
- Prompt / Skills / MCP 均有最小恶意样本回归
- 鉴权、错误结构、ZIP / URL 安全已有专项回归
- 测试执行口径已清楚区分“快速回归”和“完整回归”
- 本轮明确记录了当前未落地能力缺口，而没有擅自扩 API 范围

## 9. Claude 执行要求

Claude 本轮只负责：

- 严格按本文档补和整理测试基线
- 使用现有 `testdata/` 优先建立最小样本回归
- 汇报改动文件、测试结果和残留缺口

Claude 本轮不负责：

- 自行新增 `/v1/engines` 或 `/v1/capabilities`
- 扩张到新的 API 资源设计
- 顺手推进 `1.8` legacy 下线