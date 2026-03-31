# Phase 01 / 1.8 Codex 开工说明与审查要求

## 1. 文档定位

本文档用于固化 `1.8 - legacy 接口下线与移除` 的开工边界、风险重点与 Codex 复审标准。

说明：
- 正式实施计划由 `Codex` 编写
- `Claude` 不再负责补写实施计划，只按计划实施代码与测试
- 当前正式实施计划文件为：
  - `docs/plan/phase-01-1.8-Codex-实施计划.md`

## 2. 当前阶段判断

- 所属阶段：`Phase 1 - 统一 API 基础能力`
- 当前子阶段：`1.8 - legacy 接口下线与移除`
- 当前推进状态：`in_progress`
- 当前流程状态：`implementation`
- 前置条件：
  - `1.1-1.7` 已完成
  - `1.7` 回归基线已通过复审
  - 当前已具备删除 legacy `/api/*` 的测试基础

## 3. 本次目标

本子阶段目标是把仓库从“`/v1/*` 与 legacy `/api/*` 双轨并存”推进到“只保留 `/v1/*` 主线”的代码状态。

本次目标至少覆盖：
- 运行时移除 legacy `/api/*` 路由
- 删除旧任务存储实现
- 测试改为验证 legacy 已下线
- 验证 `/v1/*` 主线不受影响

## 4. 本次不做

为防止 `1.8` 失控扩张，本轮默认不做以下内容：
- 不重构 `/v1/*` 契约
- 不删除 `models.py`
- 不重构 adapters 的结果模型
- 不顺手实现 `/v1/engines`、`/v1/capabilities` 等新接口
- 不顺手推进限流、审计、Webhook、RBAC 等治理能力
- 不由 Claude 修改 `docs/` 基线文档

## 5. 必读文档

- `docs/phases/phase-01-统一API基础能力/1.8-legacy-接口下线与移除.md`
- `docs/plan/phase-01-1.8-Codex-实施计划.md`
- `docs/review/phase-01-1.7-Codex-复审意见.md`
- `docs/handoff/Codex-Claude-协作规约.md`

## 6. Claude 开工边界

Claude 本轮应严格按以下边界推进：
- 只移除 legacy `/api/*` 路由与其专属实现
- 只调整与 legacy 下线直接相关的测试
- 不误删 `/v1/*` 共享依赖
- 不把本轮改造成底层模型重构

推荐实施顺序：
1. 先删 `main.py` 中的 legacy router 注册
2. 再删 legacy router 文件与 `task_store.py`
3. 再补“legacy 已下线”测试
4. 最后跑 `/v1/*` 回归并汇报结果

## 7. Codex 复审重点

Codex 复审时优先看以下问题：
- 有没有真的移除运行时 legacy `/api/*` 路由，而不是只删文档
- 有没有误删 `models.py`、adapters 或 `/v1/*` 共享依赖
- 有没有把测试从“legacy 不误伤”切换为“legacy 已下线”
- `/v1/*` 回归是否仍然通过
- 是否仍有代码层面对 legacy router 的残留引用

## 8. 完成判断

`1.8` 可视为代码实施完成，当且仅当：
- 运行时不再暴露 legacy `/api/*`
- legacy 路由文件与旧任务存储已移除
- legacy 下线已有自动化测试证明
- `/v1/*` 主回归通过
- 未误伤共享模型与主线路由

## 9. 下一步建议

Claude 下一步直接按以下文档实施：
`docs/plan/phase-01-1.8-Codex-实施计划.md`

完成后停止扩张，交由 Codex 复审。
