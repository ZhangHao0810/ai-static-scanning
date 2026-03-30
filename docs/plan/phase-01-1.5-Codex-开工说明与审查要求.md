# Phase 01 / 1.5 Codex 开工说明与审查要求

## 1. 文档定位

本文档用于定义 `1.5 - MCP API Remote v1` 的开工边界、风险重点与审查标准。

说明：
- 正式实施计划由 `Codex` 编写
- `Claude` 不再负责输出实施计划，只负责按计划实施
- 当前正式实施计划文件为：
  - `docs/plan/phase-01-1.5-Codex-实施计划.md`

## 2. 当前阶段判断

- 所属阶段：`Phase 1 - 统一 API 基础能力`
- 当前子阶段：`1.5 - MCP API Remote v1`
- 当前推进状态：`in_progress`
- 当前流程状态：`implementation`
- 前置条件：
  - `1.2` 已完成，统一任务系统已可复用
  - `1.3` 已完成，Prompt v1 主路径已形成
  - `1.4` 已完成，Skills v1 主路径和 ZIP 安全治理已形成

## 3. 本次目标

本子阶段的目标是尽快形成第三条可用的 `/v1/` 扫描主路径，并补齐第三方 API 场景下必须具备的 remote URL 最小安全治理。

本次目标至少覆盖：
- 落地 `POST /v1/scans/mcp`
- 以 `target_mode=remote` 作为第一主路径
- 默认异步返回 `TaskResponse`
- 复用 `1.2` 的任务状态与结果查询接口
- 接入 `mcp_scanner` 主引擎
- 接入 `nova` 作为可选补扫引擎
- 返回统一 `ScanResult` / `TaskResponse`

## 4. 本次不做

为防止 `1.5` 失控扩张，本次默认不做以下内容：
- `stdio`
- `static`
- `config_path`
- `source_path`
- readiness / behavioral
- legacy `/api/scan/mcp/*` 路由重构
- 鉴权与配额治理

## 5. 必读文档

- `docs/phases/phase-01-统一API基础能力/1.5-MCP-API-Remote-v1.md`
- `docs/plan/phase-01-1.5-Codex-实施计划.md`
- `docs/phases/phase-01-统一API基础能力/1.2-任务持久化与任务接口.md`
- `docs/phases/phase-01-统一API基础能力/1.4-Skills-API-v1.md`
- `docs/spec/统一API-OpenAPI草案.md`
- `docs/spec/统一API-数据模型说明.md`
- `docs/spec/统一API-错误码规范.md`
- `docs/handoff/Claude-开发约束与注意事项.md`
- `docs/handoff/Claude-测试与回归样本执行手册.md`
- `docs/review/四大引擎能力矩阵.md`

## 6. Codex 审查重点

- 有没有把 `mcp_scanner` API 引擎名和内部适配器名混在一起
- 有没有把 `remote` 模式偷偷扩成 `stdio/static/config/source` 全模式平台
- 有没有把 URL 安全治理做成“先放通、后补 SSRF”的临时实现
- 有没有重复发明任务状态或聚合语义
- 是否对 `nova` 的补扫角色做了清晰边界控制
- 是否补了足够测试，尤其是 URL 安全、异步场景和引擎映射场景

## 7. 推荐实施边界

为了尽快形成可用版本，推荐 Claude 按以下边界推进：
1. 先落接口契约与 remote JSON 主路径
2. 再落 URL 安全治理最小闭环
3. 再接 `mcp_scanner`
4. 再接 `nova`
5. 最后接 `1.2` 任务系统与查询结果回路

## 8. 完成判定

`1.5` 可视为完成，当且仅当：
- `/v1/scans/mcp` 可调用
- `target_mode=remote` 主路径可用
- 默认异步模式可返回 `TaskResponse`
- 结果可通过 `1.2` 查询接口查询
- `mcp_scanner` 至少具备基础接入能力
- `nova` 至少具备可选补扫能力
- 非法 URL / SSRF 风险目标可被拦截
- 测试与文档已回填

## 9. 下一步建议

Claude 下一步直接按以下文档实施：

`docs/plan/phase-01-1.5-Codex-实施计划.md`

完成后停止，交由 Codex 复审。