# Phase 01 / 1.9 Codex 实施计划：MCP Remote 鉴权支持

本文档由 Codex 编写，作为 `1.9 - MCP Remote 鉴权支持` 的正式实施计划；Claude 后续只按本文档实施代码与测试，不自行扩张范围，也不重写方案。

## 0. 前置条件

- `1.1-1.8` 已完成，`/v1/*` 主路径、鉴权治理、回归基线与 legacy 下线均已落地
- 当前 API 服务已可交付，但 `/v1/scans/mcp` 只适合“无需鉴权的远程 MCP”
- 底层 `mcp-scanner` 已具备显式远程鉴权能力，当前缺口主要在 API 层模型与透传实现

## 1. 本次交付目标

`1.9` 的目标不是扩展新的 MCP 模式，而是在当前 `remote` 主路径上补齐更实用的接入能力：

- 为 `/v1/scans/mcp` 暴露结构化远程鉴权参数
- 支持 `bearer`、`apikey`、`custom_headers` 这三类无交互鉴权透传
- 把鉴权参数传递给 `mcp_scanner` 底层扫描器
- 确保敏感信息不会被持久化到任务库、日志或结果对象
- 更新测试与交付文档

## 2. 本次范围与非范围

### 2.1 本次要做

- 扩展 `MCPScanRequest`
- 扩展 `/v1/scans/mcp` 请求校验
- 扩展 `routers/v1_mcp.py` 的 `request_meta` 脱敏摘要
- 扩展 `adapters/cisco_mcp_scanner.py`，向底层传入显式鉴权对象/headers
- 新增或修改 MCP 路由测试、模型测试、文档说明

### 2.2 本次不做

- 不支持 `stdio` / `static`
- 不实现完整 OAuth 流程
- 不新增 token 存储、回调 URL、浏览器交互授权
- 不修改 `nova` 适配器鉴权逻辑
- 不放宽 URL 安全校验
- 不在本轮由 Claude 修改 Phase 2 文档

## 3. 关键设计决策

### 3.1 鉴权入参采用结构化对象，而不是零散顶层字段

建议在 `/v1/scans/mcp` 请求体中新增：

```json
{
  "target_mode": "remote",
  "server_url": "https://example.com/mcp",
  "remote_auth": {
    "auth_type": "bearer",
    "bearer_token": "xxxx"
  }
}
```

建议结构：

- `remote_auth.auth_type`
  - 允许值：`none`、`bearer`、`apikey`
- `remote_auth.bearer_token`
- `remote_auth.api_key`
- `remote_auth.api_key_header`
- `remote_auth.custom_headers`

其中：
- `custom_headers` 为可选 `dict[str, str]`
- `auth_type=none` 或未传 `remote_auth` 时，表示无显式鉴权

### 3.2 OAuth 不纳入 1.9

底层 `mcp-scanner` 虽支持 OAuth，但当前 API 服务是无状态、面向 Postman / 服务调用方的统一扫描入口。

如果把 OAuth 也纳入本轮，就必须处理：
- client_id / client_secret
- redirect URI
- token storage
- callback handler
- 交互式授权生命周期

这会把 `1.9` 变成新的平台能力建设，超出本轮范围。故 `1.9` 只支持无交互显式鉴权。

### 3.3 敏感值只能“用”，不能“存”

本轮的安全底线：

- `bearer_token`、`api_key`、`custom_headers` 的值不能写入 `request_meta`
- 不能出现在数据库任务记录中
- 不能在失败结果里原样回显
- 不能进入统一错误响应 `details`
- 不能写入 `raw_results`

允许保留的脱敏摘要仅限：
- `has_remote_auth`
- `remote_auth_type`
- `custom_header_names`

### 3.4 远程鉴权参数只透传给 `mcp_scanner`

当前 `/v1/scans/mcp` 允许多引擎，例如：
- `mcp_scanner`
- `nova`

但远程鉴权参数当前只应透传给 `mcp_scanner`。

`nova` 继续保持现有调用方式：
- `{"scan_type": "mcp", "target": server_url}`

不要为了“参数看起来一致”强行改 `nova`。

## 4. 建议改动文件

### 4.1 必改

- `ai-scanner/models_v1.py`
- `ai-scanner/routers/v1_mcp.py`
- `ai-scanner/adapters/cisco_mcp_scanner.py`
- `ai-scanner/tests/test_router_v1_mcp.py`

### 4.2 建议补充

- `ai-scanner/tests/test_models_v1.py`
- `docs/delivery/API服务启动与调用说明.md`
- `docs/delivery/最小可用接口清单.md`

如需补充更聚焦的专项测试，可新增：
- `ai-scanner/tests/test_mcp_auth_v1.py`

但不是必须；优先保持现有测试组织清晰。

## 5. 详细实施要求

### 5.1 请求模型

在 `models_v1.py` 中新增 MCP 远程鉴权模型，建议名称可为：
- `MCPRemoteAuthRequest`

建议字段：
- `auth_type: Literal["none", "bearer", "apikey"] = "none"`
- `bearer_token: Optional[str] = None`
- `api_key: Optional[str] = None`
- `api_key_header: Optional[str] = None`
- `custom_headers: Optional[dict[str, str]] = None`

并把它接入：
- `MCPScanRequest.remote_auth: Optional[MCPRemoteAuthRequest] = None`

### 5.2 路由校验

在 `routers/v1_mcp.py` 中新增显式校验逻辑：

- 当 `target_mode != remote` 时，沿用现有拒绝逻辑
- 当 `remote_auth` 缺失时，维持现有“无鉴权 remote”行为
- 当 `auth_type=bearer` 时：
  - `bearer_token` 必填
  - `api_key` / `api_key_header` 为空或忽略
- 当 `auth_type=apikey` 时：
  - `api_key` 必填
  - `api_key_header` 必填
- 当 `auth_type=none` 时：
  - 不要求其他字段
- `custom_headers` 若存在：
  - key / value 必须都是非空字符串

错误码建议复用：
- 缺字段：`MISSING_REQUIRED_FIELD`
- 字段值非法：`INVALID_FIELD_VALUE`
- 结构错误：`VALIDATION_ERROR`

### 5.3 request_meta 脱敏

创建任务时，`request_meta` 中只记录：

```json
{
  "server_url": "https://example.com/mcp",
  "target_mode": "remote",
  "has_remote_auth": true,
  "remote_auth_type": "bearer",
  "custom_header_names": ["X-Org-Id"]
}
```

禁止把以下值写入 `request_meta`：
- `bearer_token`
- `api_key`
- `custom_headers` 的 value

### 5.4 适配器透传

在 `adapters/cisco_mcp_scanner.py` 中：

- 引入底层 `mcp-scanner` 的显式 `Auth` / `AuthType` 或构造 helper
- 将 `bearer` / `apikey` 转换为底层可识别的鉴权对象
- 将 `custom_headers` 作为可选 headers 透传
- 只对远程 MCP 扫描调用生效

如果底层调用签名不完全一致，以底层实际可用方法为准，但必须满足：
- Bearer Token 能透传
- API Key + Header 能透传
- 自定义 Header 能透传

### 5.5 错误与脱敏

如果底层抛出鉴权异常：
- 可以把异常转为普通扫描失败或统一错误
- 但不得原样拼接敏感 token/key 到错误消息中

如需要记录异常信息，应优先输出：
- 鉴权类型
- 缺失字段名
- 远程服务返回了 401/403

不要输出：
- `Authorization: Bearer xxx`
- 明文 token
- 明文 API key

## 6. 测试口径

### 6.1 必须覆盖的模型/校验测试

- `remote_auth` 缺失时仍兼容旧请求
- `auth_type=bearer` + `bearer_token` 合法
- `auth_type=bearer` 缺 `bearer_token`
- `auth_type=apikey` + `api_key` + `api_key_header` 合法
- `auth_type=apikey` 缺任一必填字段
- `auth_type` 非法值
- `custom_headers` 非法 key/value

### 6.2 必须覆盖的路由/透传测试

- `mcp_scanner` 收到 `bearer` 鉴权透传
- `mcp_scanner` 收到 `apikey` 鉴权透传
- `mcp_scanner` 收到 `custom_headers` 透传
- `nova` 调用参数不受 `remote_auth` 影响
- `request_meta` 中只有脱敏摘要，不含敏感值

### 6.3 必须覆盖的安全测试

- 错误响应中不包含 token/key 明文
- 结果接口中不包含 token/key 明文
- 数据库存储的任务元数据中不包含 token/key 明文
- 现有 URL 安全拦截测试继续通过

### 6.4 必跑回归

- `pytest ai-scanner/tests/test_router_v1_mcp.py`
- `pytest ai-scanner/tests/test_models_v1.py`
- `pytest ai-scanner/tests/test_router_v1_scans.py`
- `pytest ai-scanner/tests/test_auth_v1.py`
- 如改动涉及主回归标记，至少补跑：
  - `pytest -m fast_regression`

交付前建议仍跑：
- `pytest tests/`

## 7. 实施顺序

建议 Claude 严格按以下顺序实施：

1. 先扩展 `models_v1.py` 中的 MCP 请求模型
2. 再扩展 `routers/v1_mcp.py` 的请求校验与 `request_meta` 脱敏
3. 再扩展 `adapters/cisco_mcp_scanner.py` 的底层鉴权透传
4. 再补测试，重点覆盖透传与脱敏
5. 最后回填交付文档中的 MCP 示例与限制说明

## 8. 完成判断

`1.9` 可视为完成，当且仅当：

- `/v1/scans/mcp` 已支持结构化显式远程鉴权参数
- `mcp_scanner` 已可透传 Bearer / API Key / custom headers
- 敏感值未落盘、未出现在错误结构和结果中
- 现有 MCP 主路径未被破坏
- 回归通过

## 9. Claude 执行要求

Claude 本轮只负责：

- 严格按本计划实现 MCP Remote 鉴权支持
- 更新测试并汇报透传与脱敏结果
- 提交 code commit

Claude 本轮不负责：

- 自行扩展 OAuth
- 新增 Phase 2 能力
- 改写 Codex 文档基线
