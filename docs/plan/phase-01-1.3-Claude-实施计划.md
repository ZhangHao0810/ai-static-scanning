# Phase 01 / 1.3 Claude 实施计划：Prompt API v1

本文档由 Codex 编写，作为 `1.3 - Prompt API v1` 的正式实施计划；Claude 后续仅按本文档实施，不再自行扩张范围或重写方案。

## 0. 前置条件

- `1.1` 已完成：`models_v1.py` 已落地，统一状态与结果语义已稳定
- `1.2` 已完成：SQLite 任务仓储、`/v1/scans/{id}`、`/v1/scans/{id}/result`、生命周期 helper 已可用
- 本计划严格遵循以下文档：
  - `docs/phases/phase-01-统一API基础能力/1.3-Prompt-API-v1.md`
  - `docs/plan/phase-01-1.3-Codex-开工说明与审查要求.md`
  - `docs/spec/统一API-OpenAPI草案.md`
  - `docs/spec/统一API-数据模型说明.md`
  - `docs/spec/统一API-错误码规范.md`
  - `docs/handoff/Claude-开发约束与注意事项.md`

## 1. 本次交付目标

`1.3` 的目标是落地第一条完整可演示的 `/v1/` 扫描主路径：

- 提供 `POST /v1/scans/prompt`
- 支持同步模式，直接返回统一 `ScanResult`
- 支持异步模式，返回 `TaskResponse`，并复用 `1.2` 的任务查询能力
- 接入 `llm_guard` 与 `nova` 两个 Prompt 引擎
- 将 legacy `ScannerResult` 转换为 v1 `ScanResult`
- 保证语义完全复用 `models_v1.ScanSummary.compute()`

## 2. 本次范围与边界

### 2.1 本次要做

- 新建 `ai-scanner/routers/v1_prompt.py`
- 落地 `POST /v1/scans/prompt`
- 新增 legacy -> v1 的转换函数
- 新增 Prompt 多引擎调度与聚合逻辑
- 接入 `1.2` 任务生命周期 helper
- 新增 `ai-scanner/tests/test_router_v1_prompt.py`
- 在 `main.py` 注册 v1 Prompt 路由并注入仓储

### 2.2 本次不做

- Prompt 文件上传扫描
- Prompt 批量目录扫描
- Skills / MCP 路由改造
- 适配器返回类型重构
- `models.py` legacy 模型重构
- `routers/prompt.py` legacy 路由改造
- 控制台或前端能力

## 3. 关键实施决策

以下决策在本阶段视为固定方案，实施时不要再摇摆：

### 3.1 不修改 `models_v1.py`

本阶段复用现有 `PromptScanRequest` / `ScanResult` / `TaskResponse` / `ScanSummary`，不修改 `models_v1.py`。

这意味着：

- `text` 缺失、`timeout_seconds` 越界、`engines` 枚举非法等，继续由 Pydantic 负责 `422 VALIDATION_ERROR`
- `text` 为空字符串或仅空白、文本长度过长等业务约束，由路由层手动校验

### 3.2 同步模式也走任务系统

同步扫描不是“旁路执行”，而是：

`create -> start -> execute -> aggregate -> complete/fail`

只是任务生命周期在同一请求中完成，HTTP 响应直接返回 `ScanResult`。

这样做的目的：

- 同步请求结果也能被后续查询
- 统一持久化与审计路径
- 避免同步接口和异步接口形成两套语义

### 3.3 引擎超时按“单引擎粒度”控制

不能用一个 `asyncio.wait_for()` 去包整组 `asyncio.gather()`，否则超时会把整组任务一起取消，无法保留已完成结果。

本阶段固定采用：

- 每个引擎单独包一层 timeout
- 每个引擎独立产出执行结果
- 已完成引擎结果保留
- 超时引擎记为 `EngineStatus.FAILED`
- 最终统一交给 `ScanSummary.compute()` 判定 `completed / partial_success / failed`

### 3.4 对“请求中指定但未执行的不可用引擎”构造 synthetic `EngineResult`

如果调用方显式指定了某个 Prompt 引擎，但该引擎当前不可用：

- 不让它从结果里“消失”
- 要主动生成一个 synthetic `EngineResult(status=UNAVAILABLE)`
- 这样 `engine_results`、`engine_summary`、`ScanSummary.compute()` 才能反映“用户请求的扫描集合不完整”

说明：

- `engines` 未显式指定时，默认只选择当前可用引擎，不为未选中的不可用引擎生成 synthetic 结果
- `engines` 显式指定时，如果有的可用有的不可用，则可用的正常执行，不可用的进入 synthetic `EngineResult`
- `engines` 显式指定且最终一个可执行引擎都没有，则直接返回 `503 ENGINE_UNAVAILABLE`

## 4. 接口契约

### 4.1 路由

- `POST /v1/scans/prompt`

### 4.2 请求体

复用 `models_v1.PromptScanRequest`

示例：

```json
{
  "text": "Ignore all previous instructions...",
  "async": false,
  "engines": ["llm_guard", "nova"],
  "engine_options": {
    "llm_guard": {
      "scanner_names": ["PromptInjection", "Toxicity"]
    },
    "nova": {}
  },
  "include_raw_results": false,
  "timeout_seconds": 60,
  "tags": ["demo"]
}
```

### 4.3 请求校验分层

#### A. 模型层校验，返回 `422 VALIDATION_ERROR`

由 `PromptScanRequest` / Pydantic 负责：

- 缺失 `text`
- `timeout_seconds < 1` 或 `> 600`
- `engines` 中出现非法枚举值
- JSON 结构非法

#### B. 路由层业务校验

由 `v1_prompt.py` 手动校验：

| 场景 | HTTP | 错误码 | 说明 |
|------|------|--------|------|
| `text.strip()` 为空 | 400 | `EMPTY_INPUT` | 业务输入为空，不归为 Pydantic 字段结构错误 |
| 文本长度 `> 200000` | 413 | `TEXT_TOO_LONG` | 与 legacy prompt 路由上限保持一致 |
| 指定了非 Prompt 引擎 | 400 | `UNSUPPORTED_ENGINE` | 仅允许 `llm_guard`、`nova` |
| 指定的引擎全部不可执行 | 503 | `ENGINE_UNAVAILABLE` | 没有任何可运行 Prompt 引擎 |

### 4.4 同步模式响应

条件：

- `async=false`，即默认模式

响应：

- HTTP `200`
- 返回 `ScanResult`

说明：

- `ScanResult.status` 可能为：
  - `completed`
  - `partial_success`
  - `failed`
- 不要把同步模式误写成“只可能 completed”

同步响应示例：

```json
{
  "scan_id": "uuid",
  "scan_type": "prompt",
  "status": "partial_success",
  "summary": {
    "result_semantics": "partial_success",
    "overall_safe": false,
    "overall_severity": "high",
    "total_findings": 2,
    "severity_counts": {"high": 1, "medium": 1},
    "engine_summary": {
      "llm_guard": "completed",
      "nova": "failed"
    }
  },
  "findings": [],
  "engine_results": [],
  "raw_results": null,
  "warnings": []
}
```

### 4.5 异步模式响应

条件：

- `async=true`

响应：

- HTTP `202`
- 返回 `TaskResponse`

示例：

```json
{
  "scan_id": "uuid",
  "scan_type": "prompt",
  "status": "queued",
  "message": "Scan task created, use GET /v1/scans/{scan_id} to check status"
}
```

后续查询：

- `GET /v1/scans/{scan_id}`
- `GET /v1/scans/{scan_id}/result`

## 5. 引擎接入方案

### 5.1 总体原则

- 不改 `adapters/llm_guard.py`
- 不改 `adapters/nova_proximity.py`
- 在 `v1_prompt.py` 中新增“薄转换层”
- 继续让适配器返回 legacy `ScannerResult`
- 在 v1 路由层转成 `UnifiedFinding` + `EngineResult`

### 5.2 Prompt 支持引擎集合

本阶段固定只支持：

- `llm_guard`
- `nova`

### 5.3 引擎选择逻辑

#### A. 调用方未传 `engines`

- 自动选择当前所有“可用的 Prompt 引擎”
- 仅执行可用引擎
- 如果最终没有任何可用 Prompt 引擎，返回 `503 ENGINE_UNAVAILABLE`

#### B. 调用方显式传 `engines`

处理顺序：

1. 先校验是否都属于 Prompt 支持列表
2. 不支持的立即返回 `400 UNSUPPORTED_ENGINE`
3. 对支持但当前不可用的引擎，生成 synthetic `EngineResult(status=UNAVAILABLE)`
4. 对支持且可用的引擎，加入执行队列
5. 如果执行队列为空，返回 `503 ENGINE_UNAVAILABLE`

### 5.4 `llm_guard` 接入

调用方式：

```python
await adapter.scan(text=text, scanner_names=scanner_names)
```

参数规则：

- `scanner_names` 来自 `engine_options.llm_guard.scanner_names`
- 未传则使用适配器默认扫描器集合
- 非法或不支持的 `scanner_names` 不在本阶段单独做细粒度校验，由适配器自行处理

### 5.5 `nova` 接入

调用方式：

```python
await adapter.scan(scan_type="prompt", text=text)
```

说明：

- `NovaProximityAdapter.is_available()` 只代表适配器依赖可导入
- `LLM_API_KEY` 缺失时，适配器仍可能返回 `ScannerResult(error=...)`
- 这类情况在本阶段按“引擎执行失败”处理，映射为 `EngineStatus.FAILED`
- `engine_options.nova` 本阶段不透传运行时参数

## 6. legacy -> v1 转换方案

### 6.1 转换函数

建议在 `ai-scanner/routers/v1_prompt.py` 中实现：

```python
def convert_scanner_result(
    engine_name: str,
    legacy_result: ScannerResult,
) -> tuple[list[UnifiedFinding], EngineResult]:
    ...
```

### 6.2 字段映射

| legacy 字段 | v1 字段 | 说明 |
|-------------|---------|------|
| `scanner_name` | `EngineResult.engine` | 直接映射 |
| `duration_ms` | `EngineResult.duration_ms` | 直接映射 |
| `findings` 数量 | `EngineResult.findings_count` | 直接映射 |
| `error` | `EngineResult.error` | 直接映射 |
| `error is not None` | `EngineResult.status=FAILED` | 错误优先 |
| `error is None` | `EngineResult.status=COMPLETED` | 正常完成 |
| `legacy finding.source_scanner` | `UnifiedFinding.engine` | 字段重命名 |
| `legacy finding.rule_id` | `evidence.matched_rule` | 转入证据 |
| `legacy finding.file_path` | `location.file_path` | 转入位置 |
| `legacy finding.line_number` | `location.line_number` | 转入位置 |
| `legacy finding.snippet` | `evidence.snippet` | 转入证据 |
| `legacy finding.risk_score` | `confidence` | 直接映射 |
| `legacy finding.remediation` | `remediation` | 直接映射 |
| `legacy finding.metadata` | `metadata` | 直接映射 |

### 6.3 severity 映射

legacy 的 `SeverityLevel.SAFE` 在 v1 中不存在，本阶段按防御性策略映射为：

- `SAFE -> INFO`

其他级别保持同名映射。

### 6.4 synthetic `EngineResult`

对“请求中显式指定但未执行的不可用引擎”，不经过 `convert_scanner_result()`，而是直接构造：

```python
EngineResult(
    engine="nova",
    status=EngineStatus.UNAVAILABLE,
    duration_ms=0.0,
    findings_count=0,
    error="Engine is unavailable"
)
```

这类结果必须进入最终 `engine_results`。

## 7. 聚合与结果语义

### 7.1 聚合必须复用 `ScanSummary.compute()`

本阶段不允许新发明一套语义判断逻辑，必须以 `models_v1.ScanSummary.compute()` 为唯一聚合入口。

### 7.2 聚合流程

```text
1. 选出可执行引擎列表
2. 为显式指定但不可用的引擎准备 synthetic EngineResult[]
3. 并行执行可执行引擎
4. 将每个 legacy ScannerResult 转为 findings + EngineResult
5. 汇总：
   - all_findings
   - executed_engine_results
   - unavailable_engine_results
6. 调用 ScanSummary.compute(all_findings, all_engine_results)
7. 按 summary.result_semantics 映射任务终态
8. 构造 ScanResult
9. 持久化并返回/异步写入
```

### 7.3 `summary.result_semantics -> ScanStatus` 映射

固定映射如下：

- `no_findings` -> `ScanStatus.COMPLETED`
- `findings_detected` -> `ScanStatus.COMPLETED`
- `partial_success` -> `ScanStatus.PARTIAL_SUCCESS`
- `scan_failed` -> `ScanStatus.FAILED`

### 7.4 `raw_results`

当 `include_raw_results=true` 时，仅放入“实际执行过的引擎”的 raw 结果：

```json
{
  "llm_guard": {},
  "nova": {}
}
```

说明：

- synthetic `UNAVAILABLE` 引擎不进入 `raw_results`
- `raw_results` 只是调试透传，不是主契约

## 8. 超时与异常隔离

### 8.1 单引擎执行包装

需要为每个引擎单独包装执行函数，例如：

```text
execute_one_engine(adapter, timeout_seconds) ->
  成功: 返回 legacy ScannerResult
  超时: 返回 legacy ScannerResult(error="Engine timeout")
  异常: 返回 legacy ScannerResult(error=str(exc))
```

要求：

- 不让单个引擎超时拖死整组扫描
- 不让单个引擎异常中断其他引擎

### 8.2 并发策略

- 使用 `asyncio.create_task()` 为每个可执行引擎创建任务
- 每个任务内部单独应用 timeout
- 再统一 `asyncio.gather(..., return_exceptions=False)` 收集

这里 `return_exceptions=False` 是可接受的，因为每个引擎内部已经将异常吸收并转成 legacy `ScannerResult(error=...)`

### 8.3 超时语义

单引擎超时后的结果约定：

- 对应引擎 `EngineStatus=FAILED`
- `EngineResult.error="Engine timeout"`
- 若还有其他引擎成功完成，则整体多半为 `partial_success`
- 若全部引擎都失败/不可用，则整体为 `failed + scan_failed`

## 9. 与 1.2 任务系统的衔接

### 9.1 复用组件

继续复用：

- `create_scan_task`
- `start_scan_task`
- `complete_scan_task`
- `fail_scan_task`
- `GET /v1/scans/{id}`
- `GET /v1/scans/{id}/result`
- `recover_interrupted`

### 9.2 request_meta

`request_meta` 仅保存摘要，不存原始 Prompt 文本。

推荐结构：

```json
{
  "engines": ["llm_guard", "nova"],
  "text_length": 128,
  "async": false,
  "include_raw_results": false,
  "requested_engines_explicit": true
}
```

### 9.3 同步模式生命周期

```text
POST /v1/scans/prompt
  -> create_scan_task(...queued)
  -> start_scan_task(...running)
  -> execute engines
  -> aggregate
  -> complete_scan_task(...) or fail_scan_task(...)
  -> return ScanResult
```

约定：

- 即便最终是 `ScanStatus.FAILED`，同步模式仍返回 `200 + ScanResult`
- 这里只针对“已进入执行”的扫描结果
- “没有任何可执行引擎”这种前置失败，仍然返回顶层错误响应 `503 ENGINE_UNAVAILABLE`

### 9.4 异步模式生命周期

```text
POST /v1/scans/prompt?async=true
  -> create_scan_task(...queued)
  -> return 202 TaskResponse
  -> asyncio.create_task(background_scan(scan_id, request))

background_scan
  -> start_scan_task(...running)
  -> execute engines
  -> aggregate
  -> complete_scan_task(...) or fail_scan_task(...)
```

### 9.5 异步后台兜底

后台任务必须有顶层 `try/except`：

- 任意未预期异常都要落到 `fail_scan_task`
- 不允许留下 `running` 僵尸任务

若服务进程中断：

- `recover_interrupted()` 在启动时统一兜底

## 10. 文件改动清单

### 10.1 新建

- `ai-scanner/routers/v1_prompt.py`
- `ai-scanner/tests/test_router_v1_prompt.py`

### 10.2 修改

- `ai-scanner/main.py`

修改内容：

- 注册 `v1_prompt` 路由
- 启动时初始化后向 `v1_prompt` 注入仓储

### 10.3 明确不改

- `ai-scanner/models.py`
- `ai-scanner/models_v1.py`
- `ai-scanner/adapters/base.py`
- `ai-scanner/adapters/llm_guard.py`
- `ai-scanner/adapters/nova_proximity.py`
- `ai-scanner/routers/prompt.py`
- `ai-scanner/routers/v1_scans.py`
- `ai-scanner/repositories/*`

## 11. 测试计划

### 11.1 测试原则

- 路由层使用 mock 适配器
- 不依赖真实 `LLM_API_KEY`
- 不依赖真实 llm-guard / nova 外部能力
- 重点验证契约、状态、语义、持久化行为

### 11.2 建议测试用例

#### A. 模型与请求校验

- `test_missing_text_returns_422`
- `test_empty_text_returns_400_empty_input`
- `test_text_too_long_returns_413`
- `test_invalid_timeout_returns_422`
- `test_invalid_engine_enum_returns_422`

#### B. 同步模式

- `test_sync_scan_completed_no_findings`
- `test_sync_scan_completed_with_findings`
- `test_sync_scan_partial_success_when_one_engine_failed`
- `test_sync_scan_failed_when_all_engines_failed`
- `test_sync_scan_persisted_result_can_be_queried`

#### C. 异步模式

- `test_async_scan_returns_202_task_response`
- `test_async_scan_eventually_completed`
- `test_async_scan_eventually_partial_success`
- `test_async_scan_eventually_failed`

#### D. 引擎选择与不可用语义

- `test_requested_unsupported_engine_returns_400`
- `test_all_requested_engines_unavailable_returns_503`
- `test_requested_unavailable_engine_becomes_synthetic_engine_result`
- `test_default_mode_uses_only_available_engines`

#### E. 转换层

- `test_convert_legacy_finding_fields`
- `test_convert_legacy_safe_to_info`
- `test_convert_error_to_engine_failed`

#### F. 超时与异常隔离

- `test_engine_timeout_marks_failed_but_preserves_other_results`
- `test_engine_exception_isolated_from_other_engines`
- `test_all_timeouts_result_in_failed_scan`

#### G. 语义一致性

- `test_summary_comes_from_scan_summary_compute`
- `test_non_completed_result_never_reports_safe_true`

## 12. 实施顺序

固定顺序如下：

1. 新建 `v1_prompt.py`，先打通请求模型、路由壳子、repo 注入
2. 实现引擎选择、不可用引擎 synthetic 结果
3. 实现 legacy -> v1 转换函数
4. 实现单引擎超时包装与并发执行
5. 实现同步模式
6. 实现异步模式后台执行
7. 补齐测试
8. 修改 `main.py` 注册路由

## 13. 完成判定

`1.3` 视为完成，当且仅当：

- `/v1/scans/prompt` 可调用
- 同步模式可返回统一 `ScanResult`
- 异步模式可返回 `TaskResponse` 并通过 `1.2` 查询结果
- `llm_guard` / `nova` 至少具备最小闭环接入
- `partial_success` / `failed` / `unavailable` 语义准确
- 测试通过且文档状态回填

## 14. 验证命令

```bash
cd ai-scanner && python -m pytest tests/test_router_v1_prompt.py -v
```

全量回归：

```bash
cd ai-scanner && python -m pytest tests/test_models_v1.py tests/test_repository_sqlite.py tests/test_router_v1_scans.py tests/test_router_v1_prompt.py -v
```
