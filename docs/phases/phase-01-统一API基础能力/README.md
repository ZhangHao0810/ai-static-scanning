# Phase 01：统一 API 基础能力

## 1. 阶段目标
本阶段目标是为 `ai-scanner` 建立统一静态扫描 API 服务的基础能力，使其具备：

- 明确的 v1 API 契约
- 可持久化的任务模型
- Prompt / Skills / MCP 三类主扫描入口
- 基础安全治理能力
- 可测试、可验收的服务骨架
- 可计划、可回收的 legacy `/api/*` 退场路径

## 2. 当前状态
当前状态：`in_progress`

当前流程状态：
`implementation`

## 3. 子阶段列表
| 子阶段 | 名称 | 目标 | 状态 |
|--------|------|------|------|
| `1.1` | 统一数据模型与状态语义 | 固化 v1 模型、状态和结果语义 | `done` |
| `1.2` | 任务持久化与任务接口 | 替换内存任务模型，建立稳定查询能力 | `done` |
| `1.3` | Prompt API v1 | 建立 Prompt 同步/异步扫描路径 | `done` |
| `1.4` | Skills API v1 | 建立 Skills 异步扫描主路径 | `done` |
| `1.5` | MCP API Remote v1 | 建立 MCP remote 主路径 | `done` |
| `1.6` | 鉴权、错误码与安全治理 | 补齐 API Key、错误码、ZIP/URL 安全 | `done` |
| `1.7` | 测试与回归基线 | 建立契约测试、样本回归和验收基线 | `done` |
| `1.8` | legacy 接口下线与移除 | 在 `/v1/*` 稳定后，退役并删除旧 `/api/*` 路径 | `in_progress` |

## 4. 输入文档
建议先阅读：

1. `docs/review/统一API服务-能力边界与建设建议.md`
2. `docs/review/四大引擎能力矩阵.md`
3. `docs/handoff/Claude-API服务实施任务拆解.md`
4. `docs/handoff/Claude-开发约束与注意事项.md`
5. `docs/handoff/Claude-测试与回归样本执行手册.md`
6. `docs/spec/统一API-OpenAPI草案.md`
7. `docs/spec/统一API-数据模型说明.md`
8. `docs/spec/统一API-错误码规范.md`
9. `docs/phases/phase-01-统一API基础能力/1.8-legacy-接口下线与移除.md`
10. `docs/plan/phase-01-1.8-Codex-实施计划.md`
11. `docs/plan/phase-01-1.8-Codex-开工说明与审查要求.md`
12. `docs/review/phase-01-1.7-Codex-复审意见.md`

## 5. 推荐推进顺序
建议顺序：
1. `1.1`
2. `1.2`
3. `1.3`
4. `1.4`
5. `1.5`
6. `1.6`
7. `1.7`
8. `1.8`

原因：
- 先定模型
- 再定任务系统
- 再尽快打通三条 `/v1/` 主入口
- 再收口服务治理和测试基线
- 最后在新接口稳定、回归基线已具备后，单独推进 legacy `/api/*` 下线与删除

当前推荐立即推进的子阶段：`1.8 - legacy 接口下线与移除`

推荐原因：
- `1.7` 已完成并通过 Codex 复审
- 当前 `/v1/*` 主路径已具备可交付的回归基线
- 当前代码中仍有真实注册的 legacy `/api/*` 入口，需要尽快清理

当前推荐流程：
- Codex：已输出 `1.8` 正式实施计划、开工说明与清理边界
- Claude：仅按 `1.8` 正式计划实施 legacy 清理，不自行扩张到 Phase 2 / 3

测试与回归基线说明：
- 根目录 `testdata/prompts/*`、`testdata/skills/*`、`testdata/mcp/*` 已作为统一回归样本资产沉淀
- `1.7` 已建立 `fast_regression` / `full_regression` 分层回归口径
- `pytest tests/` 仍是唯一真正意义上的全量完整回归命令

## 6. 阶段完成判断
本阶段可视为完成，当且仅当：

- `/v1/` 主接口明确可用
- 任务状态和结果可持久化查询
- Prompt / Skills / MCP 三类主入口可执行
- 基础安全治理已落地
- 自动化测试和回归样本基线已建立
- legacy `/api/*` 已完成下线决策、迁移确认与代码移除

## 7. 完成后下一步
本阶段完成后，进入：

`Phase 2 - 引擎能力扩展`
