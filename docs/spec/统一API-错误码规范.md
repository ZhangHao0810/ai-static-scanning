# 统一静态扫描 API 错误码规范

## 1. 文档目的

本文档用于为统一静态扫描 API 服务定义一套稳定、可读、可扩展的错误码规范。

目标是保证：

- 第三方调用方可以稳定识别错误类型
- 开发代理可以围绕错误码实现统一异常处理
- 测试可以基于错误码设计稳定断言
- 后续新增能力时仍能沿用同一套语义体系

## 2. 设计原则

- 错误码稳定，避免频繁变动
- 错误码表达“错误类别”，而不是过度绑定某个具体实现细节
- HTTP 状态码负责粗粒度分类
- 业务错误码负责细粒度语义
- 错误响应结构统一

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

字段建议说明：

- `code`
  - 稳定业务错误码
- `message`
  - 面向调用方的人类可读消息
- `details`
  - 可选，用于附带字段、引擎、限制项等信息
- `request_id`
  - 每次请求唯一标识，便于排障
- `scan_id`
  - 如果错误发生在扫描任务创建后，可携带

## 4. HTTP 状态码映射建议

| HTTP 状态码 | 用途 |
|-------------|------|
| `400` | 请求格式正确但业务参数非法 |
| `401` | 未认证或 API Key 缺失 |
| `403` | 已认证但无权限访问 |
| `404` | 资源不存在，如 scan_id 不存在 |
| `409` | 资源状态冲突，如重复提交、不可取消 |
| `413` | 上传内容过大 |
| `415` | 文件类型不支持 |
| `422` | 请求体结构合法但字段校验失败 |
| `429` | 超出限流或配额 |
| `500` | 服务内部错误 |
| `502` | 上游引擎异常或不可用 |
| `503` | 服务暂时不可用或引擎未就绪 |
| `504` | 扫描执行超时 |

## 5. 错误码分层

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
| `FORBIDDEN` | 403 | 无权限访问此资源 |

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
| `ZIP_ENTRY_LIMIT_EXCEEDED` | 400 | ZIP 文件条目过多 |
| `ZIP_UNCOMPRESSED_SIZE_EXCEEDED` | 400 | ZIP 解压后总体积超限 |
| `ZIP_PATH_TRAVERSAL_BLOCKED` | 400 | ZIP 中包含路径穿越条目 |
| `INVALID_ARCHIVE` | 400 | 非法压缩包或损坏文件 |

### 6.4 扫描目标安全类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `INVALID_URL` | 400 | URL 格式不合法 |
| `UNSUPPORTED_URL_SCHEME` | 400 | URL scheme 不允许 |
| `SSRF_BLOCKED` | 403 | 目标命中 SSRF 防护策略 |
| `PRIVATE_NETWORK_BLOCKED` | 403 | 目标为内网或保留地址 |
| `LOCAL_PATH_DISABLED` | 403 | 当前部署模式不允许本地路径扫描 |
| `TARGET_DISCOVERY_FAILED` | 400 | 无法识别扫描目标 |

### 6.5 引擎与执行类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `ENGINE_UNAVAILABLE` | 503 | 引擎未安装、未加载或未就绪 |
| `ENGINE_DISABLED` | 503 | 引擎在当前环境被禁用 |
| `ENGINE_CONFIGURATION_ERROR` | 500 | 引擎配置缺失或不合法 |
| `ENGINE_EXECUTION_FAILED` | 502 | 引擎执行失败 |
| `ENGINE_TIMEOUT` | 504 | 引擎执行超时 |
| `UPSTREAM_SERVICE_ERROR` | 502 | 上游外部服务异常 |
| `PARTIAL_ENGINE_FAILURE` | 200/207/500 | 多引擎扫描中部分失败 |

注：

- `PARTIAL_ENGINE_FAILURE` 更适合作为结果语义或状态字段，不一定单独作为顶层错误返回

### 6.6 任务与资源状态类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `SCAN_NOT_FOUND` | 404 | scan_id 不存在 |
| `SCAN_ALREADY_FINISHED` | 409 | 任务已结束，当前操作冲突 |
| `SCAN_NOT_READY` | 409 | 结果尚未可用 |
| `SCAN_CANCEL_NOT_ALLOWED` | 409 | 当前任务不可取消 |
| `IDEMPOTENCY_CONFLICT` | 409 | 幂等键冲突 |

### 6.7 限流与配额类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `RATE_LIMITED` | 429 | 请求速率超限 |
| `CONCURRENCY_LIMIT_EXCEEDED` | 429 | 并发任务数超限 |
| `QUOTA_EXCEEDED` | 429 | 配额耗尽 |
| `ENGINE_USAGE_LIMIT_EXCEEDED` | 429 | 某类高成本引擎使用超限 |

### 6.8 系统内部类

| 错误码 | HTTP | 含义 |
|--------|------|------|
| `INTERNAL_ERROR` | 500 | 通用内部错误 |
| `SERVICE_UNAVAILABLE` | 503 | 服务未就绪或维护中 |
| `DEPENDENCY_NOT_READY` | 503 | 依赖资源未就绪 |
| `PERSISTENCE_ERROR` | 500 | 数据持久化失败 |
| `SERIALIZATION_ERROR` | 500 | 结果序列化失败 |

## 7. 错误码使用建议

### 7.1 优先返回稳定错误码

不要直接把 Python 异常名、上游库异常名暴露为正式错误码。

错误码应该保持稳定，例如：

- 用 `ENGINE_EXECUTION_FAILED`
- 不用 `ValueError`
- 不用 `BadZipFile`
- 不用 `litellm.BadRequestError`

底层异常信息可放入：

- `details`
- 日志
- debug 模式输出

### 7.2 引擎错误不要伪装成安全结果

如果引擎执行失败：

- 不应自动把结果标记为 `safe`
- 应明确进入：
  - 顶层错误返回
  - 或任务结果中的 `partial_success` / `scan_failed`

### 7.3 多引擎场景的建议表达

对于多引擎扫描：

- 单个引擎失败但整体任务仍可完成时
  - 任务状态建议为 `partial_success`
  - 引擎级结果应保留失败信息
- 所有引擎都失败时
  - 任务状态建议为 `failed`

## 8. 对测试的建议

测试应至少覆盖以下错误码：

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
- `INTERNAL_ERROR`

## 9. 对 OpenAPI 的建议

在正式 OpenAPI 文档中，建议：

- 为每个核心接口至少列出 3-5 个典型错误响应
- 为通用错误结构建立统一 schema
- 让 `code` 成为稳定枚举

## 10. 最终结论

统一 API 真正需要稳定的，不只是成功响应，也包括失败响应。

一句话概括：

`错误码是第三方接入体验的一部分，不是内部实现细节。`
