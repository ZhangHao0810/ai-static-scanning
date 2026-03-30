# 统一 API 错误码规范

## 1. 文档目的

本文档用于为统一静态扫描 API 服务定义一套稳定、可读、可扩展的错误码规范。

目标是保证：

- 第三方调用方可以稳定识别错误类型
- 服务端可以围绕错误码实现统一异常处理
- 测试可以基于错误码建立稳定断言
- 后续新增能力时仍可沿用同一套语义体系

## 2. 设计原则

- 错误码应稳定，避免与底层异常名直接绑定
- HTTP 状态码负责粗粒度分类，业务错误码负责细粒度语义
- 不同 `/v1/` 接口必须返回统一错误结构
- 不直接暴露引擎内部异常名、堆栈和第三方 SDK 异常类型

## 3. 统一错误响应结构

建议所有错误都返回如下结构：

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request payload is invalid.",
    "details": {
      "field": "text"
    },
    "request_id": "req_123",
    "scan_id": null
  }
}
```

字段说明：

- `code`
  - 稳定业务错误码
- `message`
  - 面向调用方的人类可读错误信息
- `details`
  - 可选，用于附带字段、限制项、引擎名等结构化信息
- `request_id`
  - 每次请求的唯一标识，便于日志排查
- `scan_id`
  - 如果错误发生在任务创建后，可附带对应任务 ID

## 4. HTTP 状态码映射建议

| HTTP 状态码 | 用途 |
|-------------|------|
| `400` | 请求格式正确，但业务参数非法 |
| `401` | 未认证或 API Key 缺失 / 无效 |
| `403` | 已认证但被策略拒绝 |
| `404` | 资源不存在，如 `scan_id` 不存在 |
| `409` | 资源状态冲突，如结果未就绪、任务已结束 |
| `413` | 上传内容或文本过大 |
| `415` | 文件类型不支持 |
| `422` | 请求结构合法，但字段校验失败 |
| `429` | 超出限流或配额 |
| `500` | 服务内部错误 |
| `502` | 上游引擎或外部依赖执行失败 |
| `503` | 服务未就绪或引擎不可用 |
| `504` | 扫描执行超时 |

## 5. 错误码分类

建议按以下几类管理：

- 认证与授权类
- 请求校验类
- 上传与输入安全类
- 扫描目标安全类
- 引擎与执行类
- 任务与资源状态类
- 限流与配额类
- 系统内部类

## 6. 错误码清单

### 6.1 认证与授权类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `UNAUTHORIZED` | 401 | 未提供认证信息 |
| `INVALID_API_KEY` | 401 | API Key 无效 |
| `API_KEY_DISABLED` | 403 | API Key 被禁用 |
| `FORBIDDEN` | 403 | 已认证但无权访问当前资源 |

### 6.2 请求校验类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `VALIDATION_ERROR` | 422 | 请求字段校验失败 |
| `MISSING_REQUIRED_FIELD` | 422 | 缺少必填字段 |
| `INVALID_FIELD_VALUE` | 422 | 字段值不合法 |
| `UNSUPPORTED_SCAN_TYPE` | 400 | 不支持的扫描类型 |
| `UNSUPPORTED_TARGET_MODE` | 400 | 不支持的目标模式 |
| `UNSUPPORTED_ENGINE` | 400 | 请求了不支持的引擎 |

### 6.3 上传与输入安全类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `UPLOAD_TOO_LARGE` | 413 | 上传文件超过限制 |
| `UNSUPPORTED_FILE_TYPE` | 415 | 文件类型不支持 |
| `EMPTY_INPUT` | 400 | 输入为空 |
| `TEXT_TOO_LONG` | 413 | 文本长度超限 |
| `ZIP_ENTRY_LIMIT_EXCEEDED` | 400 | ZIP 条目数量超限 |
| `ZIP_UNCOMPRESSED_SIZE_EXCEEDED` | 400 | ZIP 解压后总体积超限 |
| `ZIP_PATH_TRAVERSAL_BLOCKED` | 400 | ZIP 中包含路径穿越条目 |
| `INVALID_ARCHIVE` | 400 | 非法压缩包或损坏文件 |

### 6.4 扫描目标安全类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `INVALID_URL` | 400 | URL 格式不合法 |
| `UNSUPPORTED_URL_SCHEME` | 400 | URL scheme 不被允许 |
| `SSRF_BLOCKED` | 403 | 目标命中 SSRF 防护策略 |
| `PRIVATE_NETWORK_BLOCKED` | 403 | 目标为内网、保留地址或本地地址 |
| `LOCAL_PATH_DISABLED` | 403 | 当前部署模式不允许本地路径扫描 |
| `TARGET_DISCOVERY_FAILED` | 400 | 无法识别扫描目标 |

### 6.5 引擎与执行类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `ENGINE_UNAVAILABLE` | 503 | 引擎未安装、未加载或不可用 |
| `ENGINE_DISABLED` | 503 | 引擎在当前环境被禁用 |
| `ENGINE_CONFIGURATION_ERROR` | 500 | 引擎配置缺失或非法 |
| `ENGINE_EXECUTION_FAILED` | 502 | 引擎执行失败 |
| `ENGINE_TIMEOUT` | 504 | 引擎执行超时 |
| `UPSTREAM_SERVICE_ERROR` | 502 | 上游外部服务异常 |
| `PARTIAL_ENGINE_FAILURE` | 200/207/500 | 多引擎扫描中部分失败 |

说明：

- `PARTIAL_ENGINE_FAILURE` 更适合作为结果语义或状态表达，不建议作为默认顶层错误响应。

### 6.6 任务与资源状态类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `SCAN_NOT_FOUND` | 404 | `scan_id` 不存在 |
| `SCAN_ALREADY_FINISHED` | 409 | 任务已结束，当前操作冲突 |
| `SCAN_NOT_READY` | 409 | 扫描结果尚未就绪 |
| `SCAN_CANCEL_NOT_ALLOWED` | 409 | 当前任务不允许取消 |
| `IDEMPOTENCY_CONFLICT` | 409 | 幂等键冲突 |

### 6.7 限流与配额类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `RATE_LIMITED` | 429 | 请求速率超限 |
| `CONCURRENCY_LIMIT_EXCEEDED` | 429 | 并发任务数量超限 |
| `QUOTA_EXCEEDED` | 429 | 配额耗尽 |
| `ENGINE_USAGE_LIMIT_EXCEEDED` | 429 | 高成本引擎使用超限 |

### 6.8 系统内部类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `INTERNAL_ERROR` | 500 | 通用内部错误 |
| `SERVICE_UNAVAILABLE` | 503 | 服务未就绪或维护中 |
| `DEPENDENCY_NOT_READY` | 503 | 依赖资源未就绪 |
| `PERSISTENCE_ERROR` | 500 | 持久化失败 |
| `SERIALIZATION_ERROR` | 500 | 结果序列化失败 |
| `RESULT_DATA_MISSING` | 500 | 任务已完成但结果数据缺失，可能存在数据损坏或写入不完整 |

## 7. 使用建议

### 7.1 优先返回稳定错误码

不要直接将 Python 异常名、第三方库异常名暴露为正式错误码。

例如：

- 使用 `ENGINE_EXECUTION_FAILED`
- 不使用 `ValueError`
- 不使用 `BadZipFile`
- 不使用 `litellm.BadRequestError`

底层异常信息可以放入：

- `details`
- 服务端日志
- debug 模式输出

### 7.2 引擎失败不要伪装成安全结果

如果引擎执行失败：

- 不应自动把结果标记为 `safe`
- 应明确表现为顶层错误，或在任务结果中表现为 `partial_success` / `scan_failed`

### 7.3 多引擎场景的建议表达

对于多引擎扫描：

- 单个引擎失败但整体任务仍可完成时
  - 任务状态建议为 `partial_success`
  - 引擎级结果中应保留失败信息
- 所有引擎都失败时
  - 任务状态建议为 `failed`

## 8. 测试建议

测试至少应覆盖以下错误码：

- `UNAUTHORIZED`
- `VALIDATION_ERROR`
- `UPLOAD_TOO_LARGE`
- `UNSUPPORTED_FILE_TYPE`
- `ZIP_PATH_TRAVERSAL_BLOCKED`
- `INVALID_URL`
- `SSRF_BLOCKED`
- `ENGINE_UNAVAILABLE`
- `ENGINE_EXECUTION_FAILED`
- `SCAN_NOT_FOUND`
- `RATE_LIMITED`
- `RESULT_DATA_MISSING`
- `INTERNAL_ERROR`

## 9. OpenAPI 建议

在正式 OpenAPI 文档中，建议：

- 为每个核心接口至少列出 3-5 个典型错误响应
- 为通用错误结构建立统一 schema
- 将 `code` 固化为稳定枚举

## 10. 最终说明

统一 API 真正需要稳定的，不只是成功响应，也包括失败响应。

一句话概括：

`错误码是第三方接入体验的一部分，不是内部实现细节。`
