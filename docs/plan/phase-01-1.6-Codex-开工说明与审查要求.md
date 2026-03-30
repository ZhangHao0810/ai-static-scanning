# Phase 01 / 1.6 Codex 开工说明与审查要求

## 1. 文档定位

本文档用于固化 `1.6 - 鉴权、错误码与安全治理` 的开工边界、风险重点与 Codex 复审标准。

说明：
- 正式实施计划由 `Codex` 编写
- `Claude` 不再负责补写实施计划，只按计划实现代码
- 当前正式实施计划文件为：
  - `docs/plan/phase-01-1.6-Codex-实施计划.md`

## 2. 当前阶段判断

- 所属阶段：`Phase 1 - 统一 API 基础能力`
- 当前子阶段：`1.6 - 鉴权、错误码与安全治理`
- 当前推进状态：`in_progress`
- 当前流程状态：`implementation`
- 前置条件：
  - `1.2` 已完成，统一任务系统与结果查询已可复用
  - `1.3` 已完成，Prompt v1 主路径已形成
  - `1.4` 已完成，Skills v1 与 ZIP 安全治理已形成
  - `1.5` 已完成，MCP remote v1 与 URL / SSRF 治理已形成

## 3. 本次目标

本子阶段的目标是把统一 API 从“主路径可用”推进到“对外可治理、可发布”的最小基线。

本次目标至少覆盖：
- `/v1/*` 范围内的 API Key 鉴权
- 统一错误响应结构与统一异常出口
- `request_id` 基线
- ZIP / URL 安全错误统一收口
- 引擎原始异常对外暴露收敛

## 4. 本次不做

为防止 `1.6` 失控扩张，本轮默认不做以下内容：
- RBAC
- 多租户
- 配额系统
- 限流实现
- 审计平台
- webhook
- legacy `/api/*` 全量治理

## 5. 必读文档

- `docs/phases/phase-01-统一API基础能力/1.6-鉴权-错误码与安全治理.md`
- `docs/plan/phase-01-1.6-Codex-实施计划.md`
- `docs/spec/统一API-错误码规范.md`
- `docs/spec/统一API-OpenAPI草案.md`
- `docs/spec/统一API-数据模型说明.md`
- `docs/handoff/Claude-开发约束与注意事项.md`
- `docs/handoff/Claude-API服务验收清单.md`
- `docs/handoff/Codex-Claude-协作规约.md`

## 6. Claude 开工边界

Claude 本轮应严格按以下边界推进：
- 只改 `/v1` 路由与其共享基础设施
- 不去重写 legacy `/api/*` 路由
- 不重新定义错误码体系
- 不把静态 API Key 方案扩成租户 / 配额模型
- 不在 `1.6` 顺手加入下一阶段能力

推荐实施顺序：
1. 先补配置与静态 API Key 解析
2. 再补共享错误层、异常处理器与 `request_id`
3. 再接入 `/v1/*` 鉴权
4. 再统一 ZIP / URL 安全错误转换
5. 最后补测试

## 7. Codex 审查重点

Codex 复审时优先看以下问题：
- 有没有把鉴权误扩到 legacy `/api/*`
- 有没有继续返回 `detail.error` 而不是顶层 `error`
- 有没有遗漏 `RequestValidationError` / `HTTPException` / 通用异常的统一出口
- 有没有把 ZIP / URL 安全错误继续写成各路由各自维护的局部映射
- 有没有把原始 Python 异常、第三方 SDK 异常名、堆栈直接暴露给第三方
- 有没有漏掉任务查询接口的鉴权和统一错误结构
- 有没有补足鉴权、错误结构、安全治理、异常收敛测试

## 8. 完成判断

`1.6` 可视为完成，当且仅当：
- `/v1/*` 在鉴权开启时稳定拒绝缺失 / 无效 API Key
- `/v1/*` 错误响应统一为顶层 `error`
- `request_id` 已进入错误响应与响应头
- ZIP / URL 安全错误在不同路由行为一致
- 原始引擎异常不再直接暴露给第三方
- 自动化测试已覆盖核心边界

## 9. 下一步建议

Claude 下一步直接按以下文档实施：
`docs/plan/phase-01-1.6-Codex-实施计划.md`

完成后停止扩张，交由 Codex 复审。