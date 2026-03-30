# Phase 01 / 1.5 Codex 实施计划：MCP API Remote v1

本文档由 Codex 编写，作为 `1.5 - MCP API Remote v1` 的正式实施计划；Claude 后续仅按本文档实施，不再自行扩张范围或重写方案。

## 0. 前置条件

- `1.2` 已完成：统一任务系统、任务查询与结果查询接口已可用
- `1.3` 已完成：Prompt v1 主路径已形成，可复用统一聚合与任务生命周期思路
- `1.4` 已完成：Skills v1 主路径与安全治理最小闭环已形成，可复用 async-only 主路径与安全辅助模块思路
- 当前 legacy `mcp` 路由只可作为能力参考，不可直接作为对外稳定 API 基线
- 根目录 `testdata/mcp/` 已提供 MCP 回归样本资产，后续扩展模式优先复用

## 1. 本次交付目标

`1.5` 的目标是落地第三条 `/v1/` 主路径：

- 提供 `POST /v1/scans/mcp`
- 第一版仅支持 `target_mode=remote`
- 默认异步返回 `TaskResponse`
- 复用 `1.2` 的 `GET /v1/scans/{id}` 与 `GET /v1/scans/{id}/result`
- 接入 `mcp_scanner` 主引擎
- 接入 `nova` 作为可选补扫引擎
- 为 remote 目标补齐最小可用的 URL 安全治理

## 2. 本次范围与边界

### 2.1 本次要做

- 新建 `ai-scanner/routers/v1_mcp.py`
- 新建 URL 安全处理辅助模块
- 落地 `POST /v1/scans/mcp`
- 将 legacy `ScannerResult` 转为 v1 `ScanResult`
- 接入 `mcp_scanner` 与 `nova`
- 复用 `1.2` 任务系统
- 新建 `ai-scanner/tests/test_router_v1_mcp.py`
- 在 `main.py` 注册 v1 MCP 路由并注入仓储和适配器获取函数

### 2.2 本次不做

- `stdio`
- `static`
- `config_path`
- `source_path`
- readiness / behavioral
- HTML / SARIF 导出
- legacy `/api/scan/mcp/*` 路由重构
- `models_v1.py` 大改
- 统一鉴权与配额治理

## 3. 关键实施决策

### 3.1 1.5 只支持异步 remote 主路径

MCP remote 扫描存在网络访问与多引擎聚合，第一版只做异步主路径。

接口策略：
- 请求体中 `async` 缺省视为 `true`
- 若调用方显式传 `async=false`，本阶段直接返回 `400 INVALID_FIELD_VALUE`
- 不在 `1.5` 实现同步 MCP 扫描

### 3.2 1.5 只支持 `target_mode=remote`

本阶段继续复用现有 v1 请求模型概念，但只开放 remote。

接口策略：
- `target_mode` 必须为 `remote`
- 若为 `stdio` / `static` 或其他值，返回 `400 UNSUPPORTED_TARGET_MODE`
- 本阶段不接受 `stdio_command`、`static_json`、`config_path`、`source_path` 类输入

### 3.3 对外引擎名统一使用 `mcp_scanner`

当前代码内的 MCP 适配器实际名是 `cisco_mcp`，但对外 v1 契约不应暴露这个内部命名。

本阶段固定采用：
- 对外请求/响应/文档：`mcp_scanner`
- 内部适配器映射：`mcp_scanner -> cisco_mcp`
- `nova -> nova`

### 3.4 URL 安全治理必须和主路径一起落地

不允许先做“能扫 URL”的临时版本，再留到后续阶段补 SSRF 防护。

本阶段至少同时处理：
- 非法 URL 拦截
- 非 HTTP/HTTPS scheme 拦截
- localhost / loopback 拦截
- 私网 / 保留地址拦截
- 域名解析后落到私网地址的拦截

## 4. 接口契约

### 4.1 路由

- `POST /v1/scans/mcp`

### 4.2 输入形式

使用 `application/json`

建议请求体：
- `target_mode`: 必填，固定 `remote`
- `server_url`: 必填，远程 MCP Server URL
- `async`: 可选，默认 `true`
- `engines`: 可选，数组，如 `['mcp_scanner', 'nova']`
- `engine_options`: 可选，对象
- `include_raw_results`: 可选，默认 `false`

### 4.3 请求校验

#### A. 顶层业务校验

| 场景 | HTTP | 错误码 | 说明 |
|------|------|--------|------|
| `target_mode` 非 `remote` | 400 | `UNSUPPORTED_TARGET_MODE` | 1.5 只支持 remote |
| 缺少 `server_url` | 400 | `MISSING_REQUIRED_FIELD` | remote 模式必填 |
| 显式传 `async=false` | 400 | `INVALID_FIELD_VALUE` | 1.5 只支持异步 |
| `engines` 中包含不支持引擎 | 400 | `UNSUPPORTED_ENGINE` | 仅支持 `mcp_scanner`、`nova` |
| 所有请求引擎均不可执行 | 503 | `ENGINE_UNAVAILABLE` | 无可运行引擎 |
| `engine_options` 非对象 | 400 | `INVALID_FIELD_VALUE` | 必须为 JSON object |

#### B. URL 安全校验

| 场景 | HTTP | 错误码 | 说明 |
|------|------|--------|------|
| URL 结构非法 | 400 | `INVALID_URL` | 不能解析 URL |
| 非 `http/https` scheme | 400 | `UNSUPPORTED_URL_SCHEME` | 仅允许 http/https |
| `localhost` / `127.0.0.1` / `::1` | 403 | `PRIVATE_NETWORK_BLOCKED` | 禁止本机目标 |
| 私网 / 链路本地 / 保留地址 | 403 | `PRIVATE_NETWORK_BLOCKED` | 禁止 SSRF 候选目标 |
| 域名解析后命中私网地址 | 403 | `SSRF_BLOCKED` | 禁止解析绕过 |

### 4.4 成功响应

本阶段固定：
- HTTP `202`
- 返回 `TaskResponse`

示例：

```json
{
  "scan_id": "uuid",
  "scan_type": "mcp",
  "status": "queued",
  "message": "Scan task created, use GET /v1/scans/{scan_id} to check status"
}
```

后续通过：
- `GET /v1/scans/{scan_id}`
- `GET /v1/scans/{scan_id}/result`

## 5. 引擎接入方案

### 5.1 支持引擎集合

对外支持：
- `mcp_scanner`
- `nova`

内部适配器映射：
- `mcp_scanner -> cisco_mcp`
- `nova -> nova`

### 5.2 引擎选择逻辑

#### A. 未传 `engines`

- 自动选择当前所有可用 MCP 引擎
- 至少优先尝试 `mcp_scanner`
- 若最终无可执行引擎，返回 `503 ENGINE_UNAVAILABLE`

#### B. 显式传 `engines`

- 先解析、去重并保留顺序
- 非法值立即返回 `400 UNSUPPORTED_ENGINE`
- 不可用引擎生成 synthetic `EngineResult(status=UNAVAILABLE)`
- 至少保留一个可执行引擎，否则返回 `503 ENGINE_UNAVAILABLE`

### 5.3 `mcp_scanner` 暴露边界

本阶段 `engine_options.mcp_scanner` 仅保留最小可用集：
- `analyzers`
- `scan_tools`
- `scan_prompts`
- `scan_resources`

说明：
- `scan_instructions`、`readiness`、`behavioral` 留到后续阶段
- 参数透传仅保留当前适配器已具备的能力，不提前承诺未实现项

### 5.4 `nova` 暴露边界

本阶段 `nova` 仅作为补扫引擎接入：
- 不新增新的 per-request `engine_options.nova` 契约
- 运行时继续复用当前适配器默认行为

## 6. URL 安全处理方案

### 6.1 推荐实现形态

建议新建独立 URL 安全辅助模块，例如：
- `ai-scanner/url_security.py`

职责：
- 校验 URL 合法性
- 校验 scheme
- 解析 hostname
- 拦截本地、回环、私网、保留地址
- 对域名做解析并检查解析结果
- 返回归一化后的安全 URL 或解析结果对象

### 6.2 安全校验原则

固定原则：
- 不接受非 `http/https`
- 不接受空 hostname
- 不接受带明显本地目标的 hostname
- 对字面 IP 使用 `ipaddress` 判断安全性
- 对域名使用 `socket.getaddrinfo()` 解析后再做 IP 安全判断

### 6.3 错误映射原则

- URL 格式错误 -> `INVALID_URL`
- scheme 不支持 -> `UNSUPPORTED_URL_SCHEME`
- 直接命中本地/私网目标 -> `PRIVATE_NETWORK_BLOCKED`
- DNS 解析结果命中私网目标 -> `SSRF_BLOCKED`

## 7. 执行与聚合方案

### 7.1 任务生命周期

固定流程：

```text
POST /v1/scans/mcp
  -> validate request + validate URL
  -> create_scan_task(...queued)
  -> return 202 TaskResponse
  -> asyncio.create_task(background_scan(...))

background_scan
  -> start_scan_task(...running)
  -> execute engines
  -> aggregate
  -> complete_scan_task(...) or fail_scan_task(...)
```

### 7.2 结果聚合

继续复用：
- `models_v1.UnifiedFinding`
- `models_v1.EngineResult`
- `models_v1.ScanSummary.compute()`
- `models_v1.ScanResult`

### 7.3 部分成功语义

- 单引擎失败或不可用时，不影响其他引擎结果保留
- 只要有任何引擎非 completed，则整体不能误报 `overall_safe=True`
- 全部失败/不可用时，任务状态为 `failed`

## 8. 文件改动建议

### 8.1 新建

- `ai-scanner/routers/v1_mcp.py`
- `ai-scanner/url_security.py`
- `ai-scanner/tests/test_router_v1_mcp.py`

### 8.2 修改

- `ai-scanner/main.py`

### 8.3 明确不改

- `ai-scanner/models.py`
- `ai-scanner/models_v1.py`
- `ai-scanner/routers/mcp.py`
- `ai-scanner/routers/v1_scans.py`
- `ai-scanner/repositories/*`
- `ai-scanner/adapters/*` 大重构

## 9. 测试计划

### 9.1 测试原则

- 路由层以 mock 适配器为主
- URL 安全场景以单元测试 + patch DNS 解析为主
- 回归样本以 `testdata/mcp/*` 作为样本资产参考，但 `1.5` remote-only 路由测试不强行把本地样本伪装成 remote 输入

### 9.2 必测场景

#### A. 请求与输入校验
- `target_mode != remote` -> `UNSUPPORTED_TARGET_MODE`
- 缺少 `server_url` -> `MISSING_REQUIRED_FIELD`
- `async=false` -> `INVALID_FIELD_VALUE`
- 不支持引擎 -> `UNSUPPORTED_ENGINE`
- 重复引擎去重
- `engine_options` 非对象 -> `INVALID_FIELD_VALUE`

#### B. URL 安全
- 非法 URL -> `INVALID_URL`
- 非 http/https scheme -> `UNSUPPORTED_URL_SCHEME`
- `localhost` -> `PRIVATE_NETWORK_BLOCKED`
- `127.0.0.1` / `::1` -> `PRIVATE_NETWORK_BLOCKED`
- 私网 IP -> `PRIVATE_NETWORK_BLOCKED`
- 域名解析到私网 -> `SSRF_BLOCKED`
- 公网合法 URL 可通过

#### C. 异步任务
- 202 返回 `TaskResponse`
- 后台完成后状态可查询
- 部分成功结果可查询
- 全失败结果可查询

#### D. 引擎选择与聚合
- 默认使用可用引擎
- 显式指定不可用引擎 -> synthetic `UNAVAILABLE`
- `mcp_scanner` 命名正确映射到内部适配器
- 聚合语义来自 `ScanSummary.compute()`

#### E. 引擎参数透传
- `mcp_scanner.analyzers` 透传
- `scan_tools` / `scan_prompts` / `scan_resources` 透传
- `nova` 作为补扫引擎接入

## 10. 实施顺序

1. 先实现 remote JSON 输入与基础参数校验
2. 实现 URL 安全治理辅助模块
3. 实现引擎名映射与选择逻辑
4. 实现异步后台任务与 `1.2` 任务系统衔接
5. 实现 legacy -> v1 转换与聚合
6. 补齐路由测试与 URL 安全测试
7. 回填文档状态

## 11. 完成判定

`1.5` 可视为完成，当且仅当：
- `/v1/scans/mcp` 可调用
- `target_mode=remote` 主路径可用
- 默认异步模式可返回 `TaskResponse`
- 结果可通过 `1.2` 查询接口查询
- `mcp_scanner` 至少具备基础接入能力
- `nova` 至少具备可选补扫能力
- 非法 URL / SSRF 风险目标可被拦截
- 测试与文档已回填

## 12. Claude 执行要求

Claude 本轮只负责：
- 严格按本文档实施
- 跑测试
- 汇报改动文件、测试结果与残留风险

Claude 不负责：
- 重写实施计划
- 扩大范围
- 自行改变当前阶段目标