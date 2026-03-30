# Phase 01 / 1.4 Codex 复审问题修复方案

本文档用于承接 `Phase 1 / 1.4 - Skills API v1` 首轮实现后的复审问题修复。

当前协作规则：
- `Codex` 负责输出修复方案
- `Claude` 负责严格按方案修复实现
- 修复完成后再次交由 `Codex` 复审

## 1. 修复背景

`/v1/scans/skills` 主路径已基本落地，ZIP 安全治理、任务系统复用、引擎映射方向正确，新增测试也已覆盖大量主路径场景。

但本轮复审发现 2 个阻塞性问题，尚不建议直接进入 `1.5`：

1. 对外契约字段 `async` 与实际实现字段 `run_async` 不一致
2. `engine_options` 只校验 JSON 合法性，不校验“必须为对象”，会导致后台任务异常失败

本次修复目标是把这两个问题闭环修掉，并补齐对应测试。

## 2. 本次修复目标

- 修正 Skills API 的异步字段契约，使其与 `models_v1`、文档、统一 API 约定一致
- 修正 `engine_options` 的请求校验边界，避免无效请求进入后台任务
- 补齐契约测试与负面测试，防止问题回归

## 3. 本次只做这些

- 修改 `/v1/scans/skills` 的表单字段接收逻辑
- 修改 `/v1/scans/skills` 的字段校验逻辑
- 修改对应测试
- 如有必要，补充少量注释或文档说明

## 4. 本次不做

- 不扩展 `1.4` 的能力边界
- 不重构 ZIP 安全模块
- 不修改 `models_v1.py`
- 不引入新的请求模型
- 不顺手推进 `1.5`
- 不处理 warning 清理、事件循环 fixture 优化等非阻塞项

## 5. 修复项一：统一 `async` / `run_async` 契约

### 5.1 问题描述

当前实现中，`/v1/scans/skills` 实际接收的表单字段是 `run_async`，而不是统一 API 约定的 `async`。

这会导致：
- 调用方传 `async=false` 时，不会被拦截
- 服务会错误地返回 `202`
- 与 `models_v1.SkillsScanRequest` 中 `alias="async"` 的统一约定不一致

### 5.2 修复要求

路由层必须支持对外字段名：

- `async`

本阶段建议行为：
- `async` 缺省：视为 `true`
- `async=false` / `0` / `no`：返回 `400 INVALID_FIELD_VALUE`
- `async=true` / `1` / `yes`：允许
- 非法值如 `abc`：返回 `400 INVALID_FIELD_VALUE`

### 5.3 是否兼容 `run_async`

为避免新旧调用混用引发歧义，本次建议：

- 对外正式字段统一为 `async`
- 不再继续鼓励 `run_async`

可选兼容策略：
- 若实现成本很低，可以临时兼容 `run_async`
- 但必须满足：`async` 优先级高于 `run_async`
- 且测试中必须明确覆盖冲突场景

如果 Claude 选择兼容 `run_async`，必须在交付说明中明确写清兼容策略。

更推荐的最小修复方案：
- 直接将路由字段改为 `alias="async"` 风格或等效实现
- 不再以 `run_async` 作为唯一入口

### 5.4 验收口径

至少满足：
- `async=false` -> `400 INVALID_FIELD_VALUE`
- `async=0` -> `400 INVALID_FIELD_VALUE`
- `async=true` -> `202`
- `async=abc` -> `400 INVALID_FIELD_VALUE`

## 6. 修复项二：`engine_options` 必须是 JSON 对象

### 6.1 问题描述

当前实现中：
- 只要 `engine_options` 能被 `json.loads()` 解析，就放行
- 但后续代码默认把它按 `dict` 使用
- 若调用方传 `[]`、`[1]`、`"abc"` 等 JSON 非对象值，会在后台任务中抛异常

这类错误本质是请求参数错误，不应变成异步任务失败。

### 6.2 修复要求

路由层在解析 `engine_options` 后，必须继续校验：

- 解析结果必须是 JSON object / Python `dict`

若不是对象，立即返回：
- HTTP `400`
- 错误码：`INVALID_FIELD_VALUE`

错误信息建议表达为：
- `engine_options must be a valid JSON object`

说明：
- 当前已有该错误消息，可继续复用
- 关键是不能只校验“可解析”，还必须校验“类型正确”

### 6.3 验收口径

至少满足：
- `engine_options={}` -> 正常
- `engine_options={"skill_scanner":{"use_llm":true}}` -> 正常
- `engine_options=[]` -> `400 INVALID_FIELD_VALUE`
- `engine_options=[1]` -> `400 INVALID_FIELD_VALUE`
- `engine_options="abc"` -> `400 INVALID_FIELD_VALUE`
- 非法 JSON -> `400 INVALID_FIELD_VALUE`

## 7. 建议修改文件

### 7.1 必改

- `ai-scanner/routers/v1_skills.py`
- `ai-scanner/tests/test_router_v1_skills.py`

### 7.2 非必要不改

- `ai-scanner/zip_security.py`
- `ai-scanner/main.py`
- `ai-scanner/models_v1.py`

## 8. 测试补充要求

当前测试需要补齐以下场景：

### A. `async` 契约测试

- 新增 `async=false` 返回 400
- 新增 `async=0` 返回 400
- 新增 `async=true` 返回 202
- 新增 `async=abc` 返回 400

### B. 若保留 `run_async` 兼容

则必须额外补：
- `run_async=false` 的兼容行为测试
- `async` 与 `run_async` 同时出现时的优先级测试

### C. `engine_options` 类型测试

- 非法 JSON -> 400
- JSON array -> 400
- JSON string -> 400
- JSON object -> 正常

## 9. 实施顺序建议

1. 先修 `async` 字段接收与校验逻辑
2. 再修 `engine_options` 类型校验
3. 再补测试
4. 跑 `test_router_v1_skills.py`
5. 再跑一次相关全量回归

## 10. 完成后交付格式

Claude 完成后请按以下格式汇报：

1. 改了哪些文件
2. 每个文件改了什么
3. 新增了哪些测试
4. 测试结果
5. 是否兼容 `run_async`，若兼容请说明优先级规则
6. 残留风险

## 11. 完成判定

本修复可视为完成，当且仅当：

- `async` 契约与统一 API 文档一致
- 非法 `async` 值会被正确拦截
- 非对象 `engine_options` 会在入口直接返回 `400`
- 对应新增测试通过
- 不引入 `1.4` 其他行为回退
