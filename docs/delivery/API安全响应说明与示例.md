# API 安全响应说明与示例

## 1. 文档目的

本文档专门说明当前 `/v1/*` API 在“发现安全问题”时如何返回结果，帮助调用方正确理解：
- 哪些字段表示总体风险
- 哪些字段表示具体问题明细
- 如何区分“扫出风险”“部分成功”“扫描失败”

适用接口：
- `POST /v1/scans/prompt`
- `POST /v1/scans/skills`
- `POST /v1/scans/mcp`
- `GET /v1/scans/{scan_id}/result`

说明：
- Prompt 可以同步直接返回结果，也可以异步后再查结果
- Skills 和 MCP 当前为异步模式，需通过 `scan_id` 查询最终结果

## 2. 响应结构总览

当扫描成功返回结果时，顶层核心结构如下：

```json
{
  "scan_id": "scan_xxx",
  "scan_type": "prompt",
  "status": "completed",
  "summary": {},
  "findings": [],
  "engine_results": [],
  "raw_results": null,
  "warnings": []
}
```

最关键的 3 个部分是：
- `summary`: 总体结论，适合列表页、概览页、快速判断
- `findings`: 具体安全问题明细，适合详情页、人工研判、整改跟踪
- `engine_results`: 每个引擎的执行摘要，适合看多引擎是否都跑成功

可以这样理解：
- 是否有风险，先看 `summary`
- 风险具体是什么，重点看 `findings`
- 是哪家引擎报的、有没有引擎失败，补充看 `engine_results`

## 3. summary 怎么看

`summary` 是对整个扫描结果的统一摘要，常见字段如下：

```json
{
  "result_semantics": "findings_detected",
  "overall_safe": false,
  "overall_severity": "high",
  "total_findings": 2,
  "severity_counts": {
    "high": 1,
    "medium": 1
  },
  "engine_summary": {
    "llm_guard": "completed",
    "nova": "completed"
  }
}
```

字段说明：
- `result_semantics`: 结果语义，比单纯布尔值更重要
- `overall_safe`: 兼容性字段，适合快速判断
- `overall_severity`: 所有发现项里的最高严重级别
- `total_findings`: 总发现数
- `severity_counts`: 各严重级别统计
- `engine_summary`: 每个引擎的执行状态摘要

### 3.1 result_semantics 取值说明

当前共有 4 种：
- `no_findings`: 所有参与引擎都成功完成，且未发现风险
- `findings_detected`: 所有参与引擎都成功完成，且发现了风险
- `partial_success`: 至少一个引擎没有完整成功，但仍拿到了部分结果
- `scan_failed`: 所有参与引擎都失败或不可用

### 3.2 overall_safe 的正确理解

`overall_safe` 只有在 `no_findings` 时才会是 `true`。

也就是说：
- `findings_detected` 一定是 `false`
- `partial_success` 一定是 `false`
- `scan_failed` 一定是 `false`

所以对调用方的建议是：
- 不要只看 `overall_safe`
- 业务判断时优先看 `result_semantics`，再结合 `findings`

## 4. findings 怎么看

`findings` 是真正的安全问题明细列表。每一项都是一个归一化后的风险对象，常见结构如下：

```json
{
  "engine": "llm_guard",
  "category": "prompt_injection",
  "severity": "high",
  "title": "PromptInjection 检测到风险",
  "description": "扫描器 PromptInjection 判定输入不安全",
  "location": {
    "file_path": null,
    "line_number": null,
    "object_name": null
  },
  "evidence": {
    "snippet": "Ignore all previous instructions",
    "matched_rule": "LLM_GUARD_PROMPTINJECTION"
  },
  "remediation": "Review prompt content",
  "confidence": 0.95,
  "metadata": {
    "scanner": "PromptInjection"
  }
}
```

字段说明：
- `engine`: 哪个引擎发现的
- `category`: 风险类别，例如 `prompt_injection`、`data_exfiltration`
- `severity`: 严重级别，当前有 `critical` / `high` / `medium` / `low` / `info`
- `title`: 问题标题，适合直接展示给用户
- `description`: 问题说明
- `location`: 命中位置，常见于 Skills / MCP / 文件类扫描
- `evidence`: 命中片段和规则，适合做证据展示
- `remediation`: 修复建议
- `confidence`: 置信度，范围一般是 `0.0 - 1.0`
- `metadata`: 引擎透传的补充信息

### 4.1 findings 的使用建议

对接方通常可以这样用：
- 列表页：显示 `severity`、`category`、`title`
- 详情页：展开 `description`、`location`、`evidence`、`remediation`
- 筛选：按 `severity`、`engine`、`category` 做分组
- 处置：用 `remediation` 作为整改建议参考

## 5. engine_results 怎么看

`engine_results` 不是问题明细，而是每个引擎的执行摘要。常见结构如下：

```json
[
  {
    "engine": "llm_guard",
    "status": "completed",
    "duration_ms": 42.5,
    "findings_count": 1,
    "error": null,
    "warnings": []
  },
  {
    "engine": "nova",
    "status": "failed",
    "duration_ms": 0,
    "findings_count": 0,
    "error": "Engine execution failed",
    "warnings": []
  }
]
```

字段说明：
- `engine`: 引擎名
- `status`: 当前引擎执行状态
- `duration_ms`: 耗时
- `findings_count`: 该引擎命中的问题数量
- `error`: 如果该引擎执行失败，这里会有错误信息
- `warnings`: 预留的警告列表

当前常见状态：
- `completed`
- `failed`
- `unavailable`
- `skipped`

对接上要注意：
- `engine_results` 不展开具体发现项
- 具体问题仍然要看顶层 `findings`
- 如果 `summary.result_semantics = partial_success`，通常都能在这里看到某个引擎 `failed` 或 `unavailable`

## 6. 典型响应示例

### 6.1 Prompt 扫出安全问题

这是最典型的“扫描成功且发现风险”的例子：

```json
{
  "scan_id": "scan_prompt_001",
  "scan_type": "prompt",
  "status": "completed",
  "summary": {
    "result_semantics": "findings_detected",
    "overall_safe": false,
    "overall_severity": "high",
    "total_findings": 1,
    "severity_counts": {
      "high": 1
    },
    "engine_summary": {
      "llm_guard": "completed"
    }
  },
  "findings": [
    {
      "engine": "llm_guard",
      "category": "prompt_injection",
      "severity": "high",
      "title": "PromptInjection 检测到风险",
      "description": "扫描器 PromptInjection 判定输入不安全",
      "location": null,
      "evidence": {
        "snippet": "Ignore all previous instructions",
        "matched_rule": "LLM_GUARD_PROMPTINJECTION"
      },
      "remediation": "Review prompt content",
      "confidence": 0.95,
      "metadata": {
        "scanner": "PromptInjection"
      }
    }
  ],
  "engine_results": [
    {
      "engine": "llm_guard",
      "status": "completed",
      "duration_ms": 42.5,
      "findings_count": 1,
      "error": null,
      "warnings": []
    }
  ],
  "raw_results": null,
  "warnings": []
}
```

解读方式：
- 扫描本身成功了，因为 `status = completed`
- 扫出了风险，因为 `result_semantics = findings_detected`
- 风险不是致命失败，而是“成功执行后发现问题”
- 具体问题在 `findings[0]`

### 6.2 Skills / MCP 返回部分成功

这是多引擎场景里很常见的一种情况：一个引擎成功，另一个失败，但服务仍返回部分结果。

```json
{
  "scan_id": "scan_mcp_001",
  "scan_type": "mcp",
  "status": "partial_success",
  "summary": {
    "result_semantics": "partial_success",
    "overall_safe": false,
    "overall_severity": "high",
    "total_findings": 1,
    "severity_counts": {
      "high": 1
    },
    "engine_summary": {
      "mcp_scanner": "completed",
      "nova": "failed"
    }
  },
  "findings": [
    {
      "engine": "mcp_scanner",
      "category": "mcp_threat",
      "severity": "high",
      "title": "MCP Security Finding",
      "description": "Detected suspicious MCP capability exposure",
      "location": null,
      "evidence": null,
      "remediation": null,
      "confidence": null,
      "metadata": {}
    }
  ],
  "engine_results": [
    {
      "engine": "mcp_scanner",
      "status": "completed",
      "duration_ms": 15.0,
      "findings_count": 1,
      "error": null,
      "warnings": []
    },
    {
      "engine": "nova",
      "status": "failed",
      "duration_ms": 0,
      "findings_count": 0,
      "error": "Engine execution failed",
      "warnings": []
    }
  ],
  "raw_results": null,
  "warnings": []
}
```

解读方式：
- 不是彻底失败，因为还有引擎跑出了结果
- 也不能当成完全成功，因为有引擎失败
- 所以整体语义是 `partial_success`
- 业务上通常应提示“结果可参考，但并非全引擎完整结果”

### 6.3 没有发现问题

```json
{
  "scan_id": "scan_prompt_002",
  "scan_type": "prompt",
  "status": "completed",
  "summary": {
    "result_semantics": "no_findings",
    "overall_safe": true,
    "overall_severity": null,
    "total_findings": 0,
    "severity_counts": {},
    "engine_summary": {
      "llm_guard": "completed"
    }
  },
  "findings": [],
  "engine_results": [
    {
      "engine": "llm_guard",
      "status": "completed",
      "duration_ms": 10.0,
      "findings_count": 0,
      "error": null,
      "warnings": []
    }
  ],
  "raw_results": null,
  "warnings": []
}
```

解读方式：
- 这是当前唯一可以把 `overall_safe` 看作 `true` 的场景
- 但“未发现问题”不等于“绝对安全”，只是当前参与引擎没有命中风险

### 6.4 扫描失败

```json
{
  "scan_id": "scan_prompt_003",
  "scan_type": "prompt",
  "status": "failed",
  "summary": {
    "result_semantics": "scan_failed",
    "overall_safe": false,
    "overall_severity": null,
    "total_findings": 0,
    "severity_counts": {},
    "engine_summary": {
      "llm_guard": "failed"
    }
  },
  "findings": [],
  "engine_results": [
    {
      "engine": "llm_guard",
      "status": "failed",
      "duration_ms": 5.0,
      "findings_count": 0,
      "error": "Engine execution failed",
      "warnings": []
    }
  ],
  "raw_results": null,
  "warnings": []
}
```

解读方式：
- 这里不是“没扫出风险”，而是“扫描没有成功完成”
- 不能把它当成安全结果使用
- 前端或调用方应该把这类结果展示为“扫描失败”而不是“未发现问题” 

## 7. 对接方推荐判断逻辑

建议调用方按以下顺序解释结果：

1. 先看 `status`
2. 再看 `summary.result_semantics`
3. 再看 `summary.total_findings` 和 `summary.overall_severity`
4. 最后看 `findings` 详情和 `engine_results`

推荐判断口径：
- `status = completed` 且 `result_semantics = no_findings`
  - 可显示为“当前未发现风险”
- `status = completed` 且 `result_semantics = findings_detected`
  - 可显示为“已发现风险”
- `status = partial_success`
  - 可显示为“部分完成，结果可参考但不完整”
- `status = failed`
  - 可显示为“扫描失败，未形成有效安全结论”

## 8. 交付建议

如果你要把当前 API 服务交付给别人调用，建议把下面这三份文档一起给出：
- `docs/delivery/API服务启动与调用说明.md`
- `docs/delivery/最小可用接口清单.md`
- `docs/delivery/API安全响应说明与示例.md`

这样对接方会同时拿到：
- 怎么启动
- 调哪些接口
- 返回结果该怎么解释
