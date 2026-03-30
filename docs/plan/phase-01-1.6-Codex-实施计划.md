# Phase 01 / 1.6 Codex 实施计划：鉴权、错误码与安全治理

本文档由 Codex 编写，作为 `1.6 - 鉴权、错误码与安全治理` 的正式实施计划；Claude 后续仅按本文档实施代码，不再自行扩张范围或重写方案。

## 0. 前置条件

- `1.1` 已完成：`models_v1.py` 中统一任务、结果与错误响应模型已存在
- `1.2` 已完成：SQLite 任务仓储、`/v1/scans/{id}` 与 `/v1/scans/{id}/result` 已可复用
- `1.3` 已完成：`/v1/scans/prompt` 已具备同步 / 异步主路径
- `1.4` 已完成：`/v1/scans/skills` 与 ZIP 安全治理最小闭环已落地
- `1.5` 已完成：`/v1/scans/mcp` 与 URL / SSRF 最小治理已落地
- 当前核心缺口已收敛到 `/v1` 路径的鉴权、统一错误处理和安全治理收口

## 1. 本次交付目标

`1.6` 的目标是把当前“可运行”的统一 API 推进到“可治理、可发布”的最小基线：

- 为 `/v1/*` 路径补齐 API Key 鉴权
- 将不同路由各自拼装的错误响应收敛为统一错误结构
- 统一请求校验、业务校验、引擎异常、安全拦截的错误码出口
- 将 ZIP / URL 安全治理从“局部路由实现”推进到“共享基线”
- 明确测试口径，使 Claude 可以直接按计划实施并回归

## 2. 本次范围与非范围

### 2.1 本次要做

- `/v1/*` API Key 鉴权
- 统一错误响应结构与统一异常处理
- 请求级 `request_id` 基线
- ZIP / URL 安全错误码统一映射
- 引擎异常对外暴露收敛
- 对应测试补齐

### 2.2 本次不做

- 多租户 / RBAC
- 配额系统
- 限流实现
- webhook / 审计平台
- legacy `/api/*` 路径全面改造
- 控制台、运营后台

## 3. 当前现状判断

当前代码状态已经具备 `1.6` 的良好基础，但仍存在四个关键缺口：

### 3.1 已有能力

- `models_v1.ErrorResponse` 已定义统一错误模型
- `zip_security.py` 已具备 ZIP 合法性、路径穿越、entry 数量、解压大小校验
- `url_security.py` 已具备 URL 合法性、scheme 白名单、私网拦截、DNS 解析后 SSRF 拦截
- `/v1/scans/prompt`、`/v1/scans/skills`、`/v1/scans/mcp`、`/v1/scans/{id}`、`/v1/scans/{id}/result` 已可调用

### 3.2 当前主要问题

- `/v1/*` 还没有任何 API Key 鉴权入口
- 错误响应虽然使用了 `ErrorResponse`，但当前实际很多接口返回的是 `{"detail":{"error":...}}`，与规范中的顶层 `{"error":...}` 不一致
- `RequestValidationError`、`HTTPException`、通用未捕获异常没有统一出口
- 路由内部重复维护 ZIP / URL 错误码到 HTTP 状态码的映射
- 引擎执行失败当前会把原始异常字符串直接暴露到结果或任务错误中，不符合“稳定错误码优先”的要求

### 3.3 当前结论

`1.6` 不需要推倒重来，而是要补一层共享治理基础设施，并把现有 `/v1` 路由接入这层基础设施。

## 4. 关键实施决策

### 4.1 鉴权只落在 `/v1/*`

本阶段鉴权范围固定为：

- `POST /v1/scans/prompt`
- `POST /v1/scans/skills`
- `POST /v1/scans/mcp`
- `GET /v1/scans/{scan_id}`
- `GET /v1/scans/{scan_id}/result`

本阶段不改：

- legacy `/api/*`
- 健康检查类接口

理由：

- 与 `1.6` 文档“鉴权优先落地在 `/v1/` 路径”保持一致
- 避免把 `1.6` 扩大成 legacy 全面治理

### 4.2 API Key 采用静态配置的最小版本

`1.6` 的 API Key 机制采用静态配置，不引入数据库表、租户模型或配额对象。

建议配置边界：

- 新增 `API_AUTH_ENABLED`
- 新增 `API_KEYS`
- `API_KEYS` 采用逗号分隔的静态 key 列表，支持未来平滑扩展为带 `id` 的记录
- 鉴权请求头固定使用 `X-API-Key`
- `1.6` 只接受 `X-API-Key`，不兼容 `Authorization: Bearer ...`

本阶段行为约定：

- 缺失 `X-API-Key` -> `401 UNAUTHORIZED`
- Key 存在但不合法 -> `401 INVALID_API_KEY`
- `FORBIDDEN` / `API_KEY_DISABLED` 作为规范保留码，不要求在 `1.6` 第一版全部落地

兼容性要求：

- 可以保留 `API_AUTH_ENABLED=false` 的本地开发模式
- 当 `API_AUTH_ENABLED=true` 且 `API_KEYS` 为空时，服务应在启动阶段直接失败，不允许静默放开，也不允许进入语义不明确的“全部拒绝”状态
- 但自动化测试必须覆盖 `API_AUTH_ENABLED=true` 时的拒绝和放行路径

### 4.3 统一错误响应必须改为顶层 `error`

`1.6` 之后，`/v1/*` 错误响应结构固定为：

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing API key",
    "details": null,
    "request_id": "req_xxx",
    "scan_id": null
  }
}
```

不再允许继续返回：

- `{"detail":{"error":...}}`
- 不同路由自定义不同错误 JSON

### 4.4 引入共享异常层，不再让每个路由手工拼装错误响应

建议新增统一错误模块，例如：

- `ai-scanner/api_errors.py`

建议至少包含：

- `ApiError` 异常类型
- 统一错误响应构造器
- 错误码到 HTTP 状态码的共享映射
- `ZipSecurityError` / `URLSecurityError` 转换辅助

应用层统一注册异常处理器：

- `ApiError` -> 顶层 `error`
- `RequestValidationError` -> `422 VALIDATION_ERROR`
- `HTTPException` -> 统一转换
- 未捕获异常 -> `500 INTERNAL_ERROR`

### 4.5 `request_id` 在 1.6 一并落地

建议新增请求级 `request_id` 基线：

- 每个请求自动生成 `request_id`
- 若调用方已传入 `X-Request-ID`，可复用
- 错误响应中回填 `request_id`
- 所有 `/v1/*` 响应头中返回 `X-Request-ID`
- 成功响应体不要求为 `request_id` 额外扩展返回模型

理由：

- 当前 `models_v1.ErrorDetail` 已包含 `request_id`
- 没有 `request_id`，统一错误结构会缺少可观测性价值

### 4.6 框架校验与业务校验分层保持清晰

`1.6` 固定采用以下边界：

- FastAPI / Pydantic 结构校验失败
  - 返回 `422 VALIDATION_ERROR`
- 条件必填字段缺失
  - 返回 `422 MISSING_REQUIRED_FIELD`
- 业务值非法
  - 返回 `422 INVALID_FIELD_VALUE`
- 模式 / 引擎不支持
  - 返回 `400 UNSUPPORTED_TARGET_MODE` / `UNSUPPORTED_ENGINE`

说明：

- 不要求把所有缺字段场景都细化成 `MISSING_REQUIRED_FIELD`
- 但路由层自己判断出的条件必填字段，应优先使用稳定业务错误码，而不是继续返回 ad hoc 文本

### 4.7 ZIP / URL 安全治理只做“统一收口”，不重写底层逻辑

`zip_security.py` 与 `url_security.py` 已有基础实现，`1.6` 不重构底层校验逻辑，只做收口：

- 路由不再各自维护局部映射表
- ZIP / URL 安全异常统一转换为 `ApiError`
- 同一类安全问题在不同 `/v1` 路由返回一致的 HTTP 与错误码
- 文档、测试、接口行为保持一一对应

### 4.8 引擎异常不再直接暴露原始异常字符串

这是 `1.6` 必须修掉的问题。

对外语义固定为：

- 适配器不可用 -> `ENGINE_UNAVAILABLE`
- 单引擎超时 -> `ENGINE_TIMEOUT`
- 单引擎执行失败 -> `ENGINE_EXECUTION_FAILED`
- 顶层未预期异常 -> `INTERNAL_ERROR`

落地要求：

- `ScanTask.error`
- `ScanResult.engine_results[].error`
- 顶层错误响应 `message`

都不应直接透传 Python 异常原文、第三方 SDK 异常名或堆栈。

原始异常信息只留在：

- 服务端日志
- debug 场景

## 5. 建议改动文件

### 5.1 新建

- `ai-scanner/api_errors.py`
- `ai-scanner/auth.py`
- `ai-scanner/tests/test_auth_v1.py` 或等价测试文件

### 5.2 修改

- `ai-scanner/main.py`
- `ai-scanner/config.py`
- `ai-scanner/routers/v1_prompt.py`
- `ai-scanner/routers/v1_skills.py`
- `ai-scanner/routers/v1_mcp.py`
- `ai-scanner/routers/v1_scans.py`
- 与 `/v1` 路由对应的测试文件

### 5.3 明确不改

- legacy `routers/prompt.py`
- legacy `routers/skills.py`
- legacy `routers/mcp.py`
- `models.py` legacy 模型
- 引擎 adapter 的大规模重构

## 6. 接口与行为口径

### 6.1 鉴权口径

| 场景 | HTTP | 错误码 | 说明 |
|------|------|--------|------|
| `/v1/*` 未携带 `X-API-Key` | 401 | `UNAUTHORIZED` | 缺失认证信息 |
| 携带未知 key | 401 | `INVALID_API_KEY` | key 不合法 |
| 携带合法 key | 200/202 | 无 | 正常进入原有业务流 |
| legacy `/api/*` 不带 key | 保持原行为 | 无 | `1.6` 不扩到 legacy |

### 6.2 统一错误结构口径

所有 `/v1/*` 错误响应都必须满足：

- 顶层字段为 `error`
- `error.code` 必填
- `error.message` 必填
- `error.request_id` 必填
- `error.scan_id` 在可提供时回填

### 6.3 ZIP / URL 安全口径

已存在能力在 `1.6` 中继续保留并统一出口：

- 非法 ZIP -> `INVALID_ARCHIVE`
- ZIP 路径穿越 -> `ZIP_PATH_TRAVERSAL_BLOCKED`
- ZIP entry 超限 -> `ZIP_ENTRY_LIMIT_EXCEEDED`
- ZIP 解压总大小超限 -> `ZIP_UNCOMPRESSED_SIZE_EXCEEDED`
- 非法 URL -> `INVALID_URL`
- 非法 scheme -> `UNSUPPORTED_URL_SCHEME`
- 本地 / 私网目标 -> `PRIVATE_NETWORK_BLOCKED`
- DNS 解析命中私网 -> `SSRF_BLOCKED`

### 6.4 任务查询口径

`GET /v1/scans/{scan_id}` 与 `GET /v1/scans/{scan_id}/result` 也必须接入：

- API Key 鉴权
- 统一错误结构
- `request_id`

不允许查询接口继续维持旧的 `HTTPException(detail=...)` 输出差异。

### 6.5 标准错误消息口径

对外默认消息建议固定为稳定文案，避免把底层异常文本直接拼进响应：

- `UNAUTHORIZED` -> `Missing API key`
- `INVALID_API_KEY` -> `Invalid API key`
- `ENGINE_TIMEOUT` -> `Engine execution timed out`
- `ENGINE_EXECUTION_FAILED` -> `Engine execution failed`

如需补充 `details`，应补结构化信息，不应直接透传原始堆栈或第三方异常字符串。

## 7. 测试计划

### 7.0 测试文件落点

- 新增 `ai-scanner/tests/test_auth_v1.py`
- 更新 `ai-scanner/tests/test_router_v1_prompt.py`
- 更新 `ai-scanner/tests/test_router_v1_skills.py`
- 更新 `ai-scanner/tests/test_router_v1_mcp.py`
- 更新 `ai-scanner/tests/test_router_v1_scans.py`

### 7.1 鉴权测试

- `/v1/scans/prompt` 未带 key -> `401 UNAUTHORIZED`
- `/v1/scans/skills` 未带 key -> `401 UNAUTHORIZED`
- `/v1/scans/mcp` 未带 key -> `401 UNAUTHORIZED`
- `/v1/scans/{id}` 未带 key -> `401 UNAUTHORIZED`
- `/v1/scans/{id}/result` 未带 key -> `401 UNAUTHORIZED`
- 合法 key 可以正常放行
- legacy `/api/*` 不应被本轮误伤

### 7.2 错误结构测试

- 所有 `/v1` 业务错误返回顶层 `error`
- `request_id` 存在且可从响应头获取
- `scan_id` 在任务相关错误中可回填
- 不再出现 `detail.error`

### 7.3 请求校验测试

- Pydantic 校验失败 -> `422 VALIDATION_ERROR`
- 条件必填缺失 -> `MISSING_REQUIRED_FIELD`
- 字段值非法 -> `INVALID_FIELD_VALUE`
- 不支持引擎 / 模式 -> `UNSUPPORTED_ENGINE` / `UNSUPPORTED_TARGET_MODE`

### 7.4 安全治理测试

- Skills ZIP 安全错误码仍然正确
- MCP URL / SSRF 错误码仍然正确
- 错误结构统一为顶层 `error`

### 7.5 引擎异常收敛测试

- 单引擎超时不暴露原始超时异常文本
- 单引擎执行失败不暴露原始 Python 异常字符串
- 所有引擎不可用 -> `503 ENGINE_UNAVAILABLE`
- 结果查询中的失败信息为稳定消息而非原始堆栈

## 8. 实施顺序

建议 Claude 严格按以下顺序实施：

1. 先补 `config.py` 与静态 API Key 配置解析
2. 再实现共享 `ApiError`、错误响应构造器、异常处理器、`request_id`
3. 再实现 `/v1/*` 的鉴权依赖
4. 再改造 `v1_prompt.py`、`v1_skills.py`、`v1_mcp.py`、`v1_scans.py` 接入共享错误层
5. 再统一 ZIP / URL 错误转换
6. 最后补齐鉴权、错误结构、安全治理、异常收敛测试

不要倒序从单个路由零散修补，否则很容易再次出现不同路由行为不一致。

## 9. 完成判断

`1.6` 可视为完成，当且仅当：

- `/v1/*` 路径在鉴权开启时稳定拒绝缺失 / 无效 API Key
- `/v1/*` 错误响应统一为顶层 `error`
- `request_id` 已进入错误响应与响应头
- ZIP / URL 安全错误在不同路由下结构一致
- 引擎原始异常不再直接暴露给第三方
- 自动化测试已覆盖上述核心场景

## 10. Claude 执行要求

Claude 本轮只负责：

- 严格按本文档落代码
- 更新对应测试
- 汇报改动文件、测试结果和残留风险

Claude 本轮不负责：

- 重新定义鉴权模型
- 把 `1.6` 扩展到 RBAC / 配额 / 审计平台
- 改造 legacy `/api/*` 全量接口
