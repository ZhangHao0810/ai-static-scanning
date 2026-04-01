# Phase 01 / 1.9 Codex 开工说明与审查要求

## 1. 文档定位

本文档用于固化 `1.9 - MCP Remote 鉴权支持` 的开工边界、风险重点与 Codex 复审标准。

说明：
- 正式实施计划由 `Codex` 编写
- `Claude` 不再负责补写实施计划，只按计划实施代码与测试
- 当前正式实施计划文件为：
  - `docs/plan/phase-01-1.9-Codex-实施计划.md`

## 2. 当前阶段判断

- 所属阶段：`Phase 1 - 统一 API 基础能力`
- 当前子阶段：`1.9 - MCP Remote 鉴权支持`
- 当前推进状态：`in_progress`
- 当前流程状态：`implementation`
- 前置条件：
  - `1.1-1.8` 已完成
  - 当前 API 服务已满足最小交付目标
  - 当前缺口聚焦于“带鉴权的远程 MCP 无法通过 API 层透传”

## 3. 本次目标

本子阶段目标是把当前 `/v1/scans/mcp` 从“主要支持无需鉴权 remote URL”推进到“支持显式无交互远程鉴权”的状态。

本次目标至少覆盖：
- Bearer Token 透传
- API Key + Header 透传
- custom headers 透传
- 敏感信息不落盘
- 现有 MCP 主路径与 URL 安全策略不受影响

## 4. 本次不做

为防止 `1.9` 失控扩张，本轮默认不做以下内容：
- 不支持 `stdio`
- 不支持 `static`
- 不实现 OAuth 回调流
- 不引入令牌存储或浏览器交互授权
- 不把远程鉴权扩展到 Prompt / Skills
- 不顺手推进 Phase 2 的高级能力透传
- 不由 Claude 修改阶段基线文档之外的规划文档

## 5. 必读文档

- `docs/phases/phase-01-统一API基础能力/1.9-MCP-Remote-鉴权支持.md`
- `docs/plan/phase-01-1.9-Codex-实施计划.md`
- `docs/phases/phase-01-统一API基础能力/1.6-鉴权-错误码与安全治理.md`
- `docs/handoff/Codex-Claude-协作规约.md`

## 6. Claude 开工边界

Claude 本轮应严格按以下边界推进：
- 只改 MCP Remote 相关模型、路由、适配器与测试
- 只支持无交互鉴权方式
- 必须做敏感值脱敏与不落盘保护
- 不把本轮改造成完整 OAuth 平台建设

推荐实施顺序：
1. 先补模型
2. 再补路由校验与任务元数据脱敏
3. 再补适配器透传
4. 最后补测试与文档示例

## 7. Codex 复审重点

Codex 复审时优先看以下问题：
- 有没有真的把鉴权参数传给 `mcp_scanner`，而不是只改了请求模型
- 有没有把 token / key 写进 `request_meta`、数据库、结果或错误消息
- `nova` 是否仍保持原有调用方式
- URL 安全校验是否仍然生效
- Bearer / API Key / custom headers 是否分别有测试证明

## 8. 完成判断

`1.9` 可视为代码实施完成，当且仅当：
- `/v1/scans/mcp` 可接受结构化远程鉴权参数
- `mcp_scanner` 完成 Bearer / API Key / custom headers 透传
- 敏感信息未落盘、未回显
- MCP 现有回归仍通过
- 未扩张到 OAuth 或其他新接口

## 9. 下一步建议

Claude 下一步直接按以下文档实施：
`docs/plan/phase-01-1.9-Codex-实施计划.md`

完成后停止扩张，交由 Codex 复审。
