# Phase 01 / 1.4 Codex 开工说明与审查要求

## 1. 文档定位

本文档不是 Claude 的正式实施计划，而是 `1.4 - Skills API v1` 的开工说明与审查基线。

建议工作顺序：
1. Claude 先阅读本文档和对应子阶段文档
2. Claude 在 `docs/plan/` 下补一份正式实施计划
3. Codex 按本文档审查计划
4. 审查通过后再进入代码实施

建议 Claude 的计划文件名：

`docs/plan/phase-01-1.4-Claude-实施计划.md`

## 2. 当前阶段判断

- 所属阶段：`Phase 1 - 统一 API 基础能力`
- 当前子阶段：`1.4 - Skills API v1`
- 当前推进状态：`in_progress`
- 当前流程状态：`design`
- 前置条件：
  - `1.2` 已完成，统一任务系统已可复用
  - `1.3` 已完成，Prompt v1 主路径已形成

## 3. 本次目标

本子阶段的目标是尽快形成第二条可用的 `/v1/` 扫描主路径，并补齐第三方 API 场景下必须具备的 ZIP 上传与解压安全治理。

本次目标至少覆盖：

- 落地 `POST /v1/scans/skills`
- 以 multipart ZIP 上传作为第一主路径
- 默认异步返回 `TaskResponse`
- 复用 `1.2` 的任务状态与结果查询接口
- 接入 `skill_scanner` 主引擎
- 接入 `nova` 作为可选补扫引擎
- 返回统一 `ScanResult` / `TaskResponse`

## 4. 本次不做

为防止 `1.4` 失控扩张，本次默认不做以下内容：

- 对外开放 `directory` 本地目录扫描
- 完整批量仓库扫描
- HTML / SARIF 导出
- 一次性暴露全部 analyzer / policy / formatter 参数
- legacy `/api/scan/skills` 路由重构
- MCP 路由改造

## 5. 必读文档

- `docs/phases/phase-01-统一API基础能力/1.4-Skills-API-v1.md`
- `docs/phases/phase-01-统一API基础能力/1.2-任务持久化与任务接口.md`
- `docs/phases/phase-01-统一API基础能力/1.3-Prompt-API-v1.md`
- `docs/spec/统一API-OpenAPI草案.md`
- `docs/spec/统一API-数据模型说明.md`
- `docs/spec/统一API-错误码规范.md`
- `docs/handoff/Claude-开发约束与注意事项.md`
- `docs/review/四大引擎能力矩阵.md`

## 6. Claude 实施计划最低要求

Claude 输出 `1.4` 正式实施计划时，至少要写清楚以下内容：

### 6.1 接口契约

- `POST /v1/scans/skills` 是什么输入形式
- multipart 表单字段怎么设计
- 是否要求 `input_mode=zip`
- 异步模式返回什么
- 结果通过哪些接口查询

### 6.2 ZIP 安全治理方案

- 如何校验 ZIP 文件合法性
- 如何防止路径穿越
- 如何限制 entry 数量
- 如何限制解压后总大小
- 临时目录如何创建和清理
- 错误码如何映射：
  - `INVALID_ARCHIVE`
  - `ZIP_PATH_TRAVERSAL_BLOCKED`
  - `ZIP_ENTRY_LIMIT_EXCEEDED`
  - `ZIP_UNCOMPRESSED_SIZE_EXCEEDED`

### 6.3 引擎接入策略

- API 契约中的 `skill_scanner` 如何映射到当前代码中的实际适配器
- 不要直接把内部适配器名 `cisco_skill` 暴露给第三方
- `nova` 如何作为补扫引擎接入
- 本次 1.4 准备暴露哪些 `engine_options`
- 明确哪些高级 analyzer / policy 选项留到后续阶段

### 6.4 结果聚合与语义

- 如何复用 `models_v1`
- 如何构造 `summary / findings / engine_results`
- 如何处理单引擎失败与部分成功
- 如何保证任何非完整结果都不会误报 `overall_safe=True`

### 6.5 测试计划

- 路由层测试
- ZIP 安全测试
- 引擎选择测试
- 异步任务测试
- 部分成功 / 全失败测试
- 临时目录清理或资源释放测试

## 7. Codex 审查重点

- 有没有把 `skill_scanner` API 引擎名和当前内部适配器名混在一起
- 有没有把 ZIP 上传做成“不安全但先跑通”的临时实现
- 有没有重复发明任务状态或聚合语义
- 有没有把 `1.4` 扩成完整仓库扫描平台
- 是否对 `nova` 的补扫角色做了清晰边界控制
- 是否补了足够测试，尤其是 ZIP 安全和异步场景

## 8. 推荐实施边界

为了尽快形成可用版本，推荐 Claude 按以下边界推进：

1. 先落接口契约与 multipart ZIP 主路径
2. 再落 ZIP 安全治理最小闭环
3. 再接 `skill_scanner`
4. 再接 `nova`
5. 最后接 `1.2` 任务系统与查询结果回路

## 9. 本子阶段完成判定

`1.4` 可视为完成，当且仅当：

- `/v1/scans/skills` 可调用
- ZIP 上传主路径可用
- 默认异步模式可返回 `TaskResponse`
- 结果可通过 `1.2` 查询接口查询
- `skill_scanner` 至少具备基础接入能力
- `nova` 至少具备可选补扫能力
- ZIP 路径穿越与非法压缩包可被拦截
- 测试与文档已回填

## 10. 下一步建议

Claude 下一步直接输出：

`docs/plan/phase-01-1.4-Claude-实施计划.md`

输出后再由 Codex 进行计划审查，然后进入代码实施。
