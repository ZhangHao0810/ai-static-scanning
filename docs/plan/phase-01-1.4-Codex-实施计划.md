# Phase 01 / 1.4 Codex 实施计划：Skills API v1

本文档由 Codex 编写，作为 `1.4 - Skills API v1` 的正式实施计划；Claude 后续仅按本文档实施，不再自行扩张范围或重写方案。

## 0. 前置条件

- `1.2` 已完成：统一任务系统、任务查询与结果查询接口已可用
- `1.3` 已完成：Prompt v1 主路径已形成，可复用统一聚合与任务生命周期思路
- 当前 legacy `skills` 路由只可作为能力参考，不可直接作为对外稳定 API 基线
- 根目录 `testdata/skills/` 已提供可复用样本，后续测试默认优先复用

## 1. 本次交付目标

`1.4` 的目标是落地第二条 `/v1/` 主路径：

- 提供 `POST /v1/scans/skills`
- 以 multipart ZIP 上传作为唯一对外输入主路径
- 默认异步返回 `TaskResponse`
- 复用 `1.2` 的 `GET /v1/scans/{id}` 与 `GET /v1/scans/{id}/result`
- 接入 `skill_scanner` 主引擎
- 接入 `nova` 作为可选补扫引擎
- 为 ZIP 上传补齐最小可用的安全治理

## 2. 本次范围与边界

### 2.1 本次要做

- 新建 `ai-scanner/routers/v1_skills.py`
- 新建 ZIP 安全处理辅助模块
- 落地 `POST /v1/scans/skills`
- 将 legacy `ScannerResult` 转为 v1 `ScanResult`
- 接入 `skill_scanner` 与 `nova`
- 复用 `1.2` 任务系统
- 新建 `ai-scanner/tests/test_router_v1_skills.py`
- 在 `main.py` 注册 v1 Skills 路由并注入仓储和适配器获取函数

### 2.2 本次不做

- 对外开放 `directory` 本地目录扫描
- 完整批量仓库扫描
- HTML / SARIF 导出
- 一次性暴露全部 analyzer / policy / formatter 参数
- legacy `/api/scan/skills` 路由重构
- `models_v1.py` 大改
- MCP 路由改造

## 3. 关键实施决策

### 3.1 1.4 只支持异步主路径

Skills 扫描天然更慢、更重，本阶段只做异步主路径。

接口策略：
- 表单中 `async` 缺省视为 `true`
- 若调用方显式传 `async=false`，本阶段直接返回 `400 INVALID_FIELD_VALUE`
- 不在 `1.4` 实现同步 Skills 扫描

### 3.2 不修改 `models_v1.py`

本阶段继续复用现有 v1 结果模型与任务模型，不修改 `models_v1.py`。

说明：
- 请求体为 multipart 表单，不强行复用 `SkillsScanRequest` 做直接入参
- 但结果、任务状态、聚合语义必须继续复用 `models_v1`

### 3.3 对外引擎名统一使用 `skill_scanner`

当前代码内的 Skills 适配器实际名是 `cisco_skill`，但对外 v1 契约不应暴露这个内部命名。

本阶段固定采用：
- 对外请求/响应/文档：`skill_scanner`
- 内部适配器映射：`skill_scanner -> cisco_skill`
- `nova -> nova`

### 3.4 ZIP 安全治理必须和主路径一起落地

不允许先做“能解压”的临时版本，再留到后续阶段补安全。

本阶段至少同时处理：
- 非法 ZIP 拦截
- 路径穿越拦截
- entry 数量限制
- 解压后总大小限制
- 临时目录清理

## 4. 接口契约

### 4.1 路由

- `POST /v1/scans/skills`

### 4.2 输入形式

使用 `multipart/form-data`

推荐字段：
- `file`: 必填，Skills ZIP 包
- `async`: 可选，默认 `true`
- `engines`: 可选，逗号分隔字符串，如 `skill_scanner,nova`
- `engine_options`: 可选，JSON 字符串
- `include_raw_results`: 可选，默认 `false`

### 4.3 请求校验

#### A. 顶层业务校验

| 场景 | HTTP | 错误码 | 说明 |
|------|------|--------|------|
| 未上传文件 | 422 | `VALIDATION_ERROR` | FastAPI 表单缺字段 |
| 文件扩展名不是 `.zip` | 400 | `UNSUPPORTED_FILE_TYPE` | 仅支持 ZIP |
| 显式传 `async=false` | 400 | `INVALID_FIELD_VALUE` | 1.4 只支持异步 |
| `engines` 中包含不支持引擎 | 400 | `UNSUPPORTED_ENGINE` | 仅支持 `skill_scanner`、`nova` |
| 所有请求引擎均不可执行 | 503 | `ENGINE_UNAVAILABLE` | 无可运行引擎 |
| 上传文件超过 `config.MAX_UPLOAD_SIZE` | 413 | `UPLOAD_TOO_LARGE` | 统一上传限制 |

#### B. ZIP 安全校验

| 场景 | HTTP | 错误码 | 说明 |
|------|------|--------|------|
| 非法 ZIP / 损坏压缩包 | 400 | `INVALID_ARCHIVE` | 不能解析 ZIP |
| 路径穿越条目 | 400 | `ZIP_PATH_TRAVERSAL_BLOCKED` | 禁止写出目标目录外 |
| entry 数量超限 | 400 | `ZIP_ENTRY_LIMIT_EXCEEDED` | 防止 ZIP Bomb |
| 解压后总大小超限 | 400 | `ZIP_UNCOMPRESSED_SIZE_EXCEEDED` | 防止超大解压 |

### 4.4 成功响应

本阶段固定：
- HTTP `202`
- 返回 `TaskResponse`

示例：

```json
{
  "scan_id": "uuid",
  "scan_type": "skills",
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
- `skill_scanner`
- `nova`

内部适配器映射：
- `skill_scanner -> cisco_skill`
- `nova -> nova`

### 5.2 引擎选择逻辑

#### A. 未传 `engines`

- 自动选择当前所有可用 Skills 引擎
- 至少优先尝试 `skill_scanner`
- 若最终无可执行引擎，返回 `503 ENGINE_UNAVAILABLE`

#### B. 显式传 `engines`

- 先解析、去重并保留顺序
- 非法值立即返回 `400 UNSUPPORTED_ENGINE`
- 不可用引擎生成 synthetic `EngineResult(status=UNAVAILABLE)`
- 至少保留一个可执行引擎，否则返回 `503 ENGINE_UNAVAILABLE`

### 5.3 `skill_scanner` 暴露边界

本阶段只暴露“最小可用集” `engine_options.skill_scanner`：
- `use_behavioral`
- `use_llm`
- `enable_meta`
- `policy`
- `custom_rules`

说明：
- 若当前内部适配器暂不支持其中某些参数，需要在计划实现中明确“支持哪些、忽略哪些”
- 但对外契约层要提前留边界，不要再叫 `use_llm` 之类完全脱离计划自由发挥

### 5.4 `nova` 暴露边界

本阶段 `engine_options.nova` 仅保留最小可用集：
- `recursive`
- `rule_file`
- `evaluator`

若当前适配器暂不支持运行时透传，可先静默忽略未实现项，但必须在结果或文档中说明，不得伪装成已生效。

## 6. ZIP 安全处理方案

### 6.1 推荐实现形态

建议新建一个独立 ZIP 安全辅助模块，例如：
- `ai-scanner/zip_security.py`

职责：
- 校验 ZIP 合法性
- 逐 entry 做安全检查
- 控制 entry 数量与总解压大小
- 安全解压到临时目录
- 返回解压目录路径与元信息

### 6.2 安全解压原则

固定原则：
- 不直接调用 `extractall()` 作为最终实现
- 每个 entry 必须先检查归一化路径是否仍在目标根目录下
- 必须跳过目录之外的路径
- 必须累计 entry 数与总解压大小

### 6.3 临时目录管理

- 每次扫描创建独立临时目录
- ZIP 文件与解压目录都放在该目录下
- 无论成功/失败，都在 `finally` 中清理

## 7. 执行与聚合方案

### 7.1 任务生命周期

固定流程：

```text
POST /v1/scans/skills
  -> create_scan_task(...queued)
  -> return 202 TaskResponse
  -> asyncio.create_task(background_scan(...))

background_scan
  -> start_scan_task(...running)
  -> validate zip
  -> extract zip safely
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

- `ai-scanner/routers/v1_skills.py`
- `ai-scanner/zip_security.py`
- `ai-scanner/tests/test_router_v1_skills.py`

### 8.2 修改

- `ai-scanner/main.py`

### 8.3 明确不改

- `ai-scanner/models.py`
- `ai-scanner/models_v1.py`
- `ai-scanner/routers/skills.py`
- `ai-scanner/routers/v1_scans.py`
- `ai-scanner/repositories/*`
- `ai-scanner/adapters/*` 大重构

## 9. 测试计划

### 9.1 测试原则

- 路由层以 mock 适配器为主
- ZIP 安全场景可用内存构造压缩包
- 回归样本默认优先复用根目录 `testdata/skills/*`

### 9.2 必测场景

#### A. 请求与输入校验
- 缺少文件 -> 422
- 非 zip 文件 -> `UNSUPPORTED_FILE_TYPE`
- `async=false` -> `INVALID_FIELD_VALUE`
- 不支持引擎 -> `UNSUPPORTED_ENGINE`
- 重复引擎去重

#### B. ZIP 安全
- 非法 ZIP -> `INVALID_ARCHIVE`
- 路径穿越条目 -> `ZIP_PATH_TRAVERSAL_BLOCKED`
- entry 超限 -> `ZIP_ENTRY_LIMIT_EXCEEDED`
- 解压总大小超限 -> `ZIP_UNCOMPRESSED_SIZE_EXCEEDED`
- 临时目录最终清理

#### C. 异步任务
- 202 返回 `TaskResponse`
- 后台完成后状态可查询
- 部分成功结果可查询
- 全失败结果可查询

#### D. 引擎选择与聚合
- 默认使用可用引擎
- 显式指定不可用引擎 -> synthetic `UNAVAILABLE`
- `skill_scanner` 命名正确映射到内部适配器
- 聚合语义来自 `ScanSummary.compute()`

#### E. 回归样本
至少补一组基于根目录 `testdata/skills/` 的样本测试或执行说明：
- `testdata/skills/vuln-prompt-injection.zip`
- `testdata/skills/vuln-data-exfil.zip`
- `testdata/skills/vuln-privilege-escalation.zip`

## 10. 实施顺序

1. 先实现 multipart ZIP 输入与基础参数解析
2. 实现 ZIP 安全治理辅助模块
3. 实现引擎名映射与选择逻辑
4. 实现异步后台任务与 `1.2` 任务系统衔接
5. 实现 legacy -> v1 转换与聚合
6. 补齐路由测试与 ZIP 安全测试
7. 回填文档状态

## 11. 完成判定

`1.4` 可视为完成，当且仅当：
- `/v1/scans/skills` 可调用
- ZIP 上传主路径可用
- 默认异步模式可返回 `TaskResponse`
- 结果可通过 `1.2` 查询接口查询
- `skill_scanner` 至少具备基础接入能力
- `nova` 至少具备可选补扫能力
- ZIP 路径穿越与非法压缩包可被拦截
- 已至少复用部分 `testdata/skills/*` 做回归验证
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
