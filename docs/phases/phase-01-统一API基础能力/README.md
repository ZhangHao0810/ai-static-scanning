# Phase 01：统一 API 基础能力

## 1. 阶段目标
本阶段目标是为 `ai-scanner` 建立统一静态扫描 API 服务的基础能力，使其具备：

- 明确的 v1 API 契约
- 可持久化的任务模型
- Prompt / Skills / MCP 三类主扫描入口
- 基础安全治理
- 可测试、可验收的服务骨架

## 2. 当前状态
`in_progress`

当前流程状态：

`design`

## 3. 子阶段列表
| 子阶段 | 名称 | 目标 | 状态 |
|--------|------|------|------|
| `1.1` | 统一数据模型与状态语义 | 固化 v1 模型、状态和结果语义 | `done` |
| `1.2` | 任务持久化与任务接口 | 替换内存任务模型，建立稳定查询能力 | `done` |
| `1.3` | Prompt API v1 | 建立 Prompt 同步/异步扫描路径 | `done` |
| `1.4` | Skills API v1 | 建立 Skills 异步扫描主路径 | `in_progress` |
| `1.5` | MCP API Remote v1 | 建立 MCP remote 主路径 | `planned` |
| `1.6` | 鉴权、错误码与安全治理 | 补齐 API Key、错误码、ZIP/URL 安全 | `planned` |
| `1.7` | 测试与回归基线 | 建立契约测试、样本回归和验收基线 | `planned` |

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

## 5. 推荐推进顺序
建议顺序：
1. `1.1`
2. `1.2`
3. `1.3`
4. `1.4`
5. `1.5`
6. `1.6`
7. `1.7`

原因：
- 先定模型
- 再定任务系统
- 再尽快打通最可演示的主入口
- 再补另外两类扫描接口
- 最后完善治理与测试基线

当前推荐立即推进的子阶段：
`1.4 - Skills API v1`

推荐原因：
- `1.3` 已完成，项目已经具备可用的 Prompt v1 主入口
- `1.4` 是把统一 API 从 Prompt 扩展到 Skills 的下一条主路径
- `1.4` 还能顺带把 ZIP 上传与解压安全治理的最小闭环落下来，为后续 `1.5` 打基础

当前推荐流程：
- Codex：已输出 `docs/plan/phase-01-1.4-Codex-实施计划.md`
- Claude：严格按该计划进入 `implementation`

测试样本建议：
- 默认优先复用根目录 `testdata/skills/*`
- 安全异常样本可优先使用手工构造 ZIP + `testdata/skills/*.zip` 组合验证

## 6. 阶段完成判断
本阶段可视为完成，当且仅当：

- `/v1/` 主接口明确可用
- 任务状态和结果可持久化查询
- Prompt / Skills / MCP 三类主入口可执行
- 基础安全治理已落地
- 自动化测试和回归样本基线已建立

## 7. 完成后下一步
本阶段完成后，进入：

`Phase 2 - 引擎能力扩展`
