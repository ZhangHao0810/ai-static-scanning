# Phase 01 / 1.3 Codex 开工说明与审查要求

## 1. 文档定位
本文档不是 Claude 的正式实施计划，而是 `1.3 - Prompt API v1` 的开工说明与审查基线。

建议工作顺序：
1. Claude 先阅读本文档和对应子阶段文档
2. Claude 在 `docs/plan/` 下补一份正式实施计划
3. Codex 按本文档审查计划
4. 审查通过后再进入代码实施

建议 Claude 的计划文件名：

`docs/plan/phase-01-1.3-Claude-实施计划.md`

## 2. 当前阶段判断
- 所属阶段：`Phase 1 - 统一 API 基础能力`
- 当前子阶段：`1.3 - Prompt API v1`
- 当前推进状态：`in_progress`
- 当前流程状态：`design`
- 前置条件：`1.2` 已完成，任务持久化与查询接口已经可用

## 3. 本次目标
本子阶段的目标是让项目尽快形成第一条完整、可演示、可调用的统一扫描 API 主路径。

本次目标应至少覆盖：
- 落地 `POST /v1/scans/prompt`
- 支持默认同步扫描
- 明确 `async=true` 时如何接入 `1.2` 的任务系统
- 接入 `llm_guard` 与 `nova`
- 返回统一 `ScanResult` / `TaskResponse`

## 4. 本次不做
为防止 `1.3` 失控扩张，本次默认不做以下内容：
- Prompt 文件上传扫描
- Prompt 批量目录扫描
- Skills / MCP 路由改造
- adapters 大重构
- 控制台能力

## 5. 必读文档
- `docs/phases/phase-01-统一API基础能力/1.3-Prompt-API-v1.md`
- `docs/phases/phase-01-统一API基础能力/1.2-任务持久化与任务接口.md`
- `docs/spec/统一API-OpenAPI草案.md`
- `docs/spec/统一API-数据模型说明.md`
- `docs/spec/统一API-错误码规范.md`
- `docs/handoff/Claude-开发约束与注意事项.md`

## 6. Claude 实施计划最低要求
Claude 输出 `1.3` 正式实施计划时，至少要写清楚以下内容：

### 6.1 接口契约
- `POST /v1/scans/prompt` 请求体结构
- 同步模式返回什么
- 异步模式返回什么
- `async=true` 与 `1.2` 任务系统如何衔接

### 6.2 引擎接入策略
- `llm_guard` 如何接入
- `nova` 如何接入
- 如何处理单引擎失败与部分成功
- 是否保留 `engine_options` 透传

### 6.3 结果聚合
- 如何复用 `models_v1`
- 如何构造 `summary / findings / engine_results`
- 如何保证语义与 `1.1` 一致

### 6.4 测试计划
- 路由层测试
- 引擎选择测试
- 同步/异步模式测试
- 错误分支测试
- 语义一致性测试

## 7. Codex 审查重点
- 有没有重复发明任务状态或结果语义
- 有没有为了接 Prompt API 去改坏 `1.2` 仓储边界
- `llm_guard` / `nova` 的接入是否最小闭环
- 是否把 legacy `/api/scan/prompt` 和 `/v1/scans/prompt` 混在一起
- 是否补了足够测试，尤其是部分成功和异步场景

## 8. 推荐实施边界
为了尽快形成可演示版本，推荐 Claude 按以下边界推进：
1. 先落请求/响应模型与路由壳子
2. 再接 `llm_guard`
3. 再接 `nova`
4. 最后接 `async=true` 与 `1.2` 的任务系统

## 9. 本子阶段完成判定
`1.3` 可视为完成，当且仅当：
- `/v1/scans/prompt` 可调用
- 同步模式可返回统一结果
- 异步模式可复用 `1.2` 查询能力
- `llm_guard` / `nova` 至少具备基础接入能力
- 测试与文档已回填

## 10. 下一步建议
Claude 下一步直接输出：

`docs/plan/phase-01-1.3-Claude-实施计划.md`

输出后再由 Codex 进行计划审查，然后进入代码实施。