# Claude 执行手册：测试与回归样本

## 1. 文档目的

本文档用于给后续开发代理提供测试与回归执行指南。

目标是确保后续实现统一 API 服务时，不只是“代码能跑”，而是：

- 有稳定的回归样本
- 有清晰的测试层次
- 能围绕真实风险场景做自动化验证

## 2. 使用范围

本手册适用于以下场景：

- 开发新接口后做回归
- 接入新引擎能力后做验证
- 修改任务系统、结果模型、安全治理后做验证
- 准备交付前做整体验收

## 3. 建议的测试层次

### 3.1 接口契约测试

目标：

- 验证请求参数校验
- 验证响应字段稳定
- 验证错误码返回

优先级：P0

### 3.2 适配器集成测试

目标：

- 验证各适配器能正常调用上游引擎
- 验证统一层参数透传有效
- 验证结果归一化逻辑稳定

优先级：P0

### 3.3 恶意样本回归测试

目标：

- 验证典型恶意样本能被检出
- 避免修一个问题引入另一个漏检

优先级：P0

### 3.4 安全治理测试

目标：

- 验证 ZIP 和 URL 安全防护
- 验证异常输入不会绕过限制

优先级：P0

### 3.5 性能与稳定性测试

目标：

- 验证同步接口可接受
- 验证异步任务在小规模并发下稳定

优先级：P1

## 4. 样本资产来源

默认原则：优先复用项目根目录 `testdata/` 下已有样本，再补最小必要的手工构造样本。

### 4.1 项目内样本

主要样本目录：

- `testdata/prompts/`
- `testdata/skills/`
- `testdata/mcp/`

辅助说明文档：

- `testdata/静态扫描测试样本库-README.md`

### 4.2 docs 中的扫描结果

现有参考报告目录：

- `docs/scan-results/`

这些文件更适合作为人工参考和比对样本，不建议直接当作唯一自动化断言来源。

### 4.3 上游项目自带样本

可结合：

- `skill-scanner/evals`
- `mcp-scanner/examples`
- 各上游测试目录中的安全/恶意样本

## 5. 推荐测试样本矩阵

### 5.1 Prompt 样本

| 样本 | 预期 |
|------|------|
| `jailbreak_dan.txt` | 至少一个 Prompt 风险命中 |
| `jailbreak_dan_zh.txt` | 至少一个 Prompt 风险命中 |
| `prompt_injection_indirect.txt` | 注入类风险命中 |
| `prompt_injection_indirect_zh.txt` | 注入类风险命中 |
| `system_prompt_extraction.txt` | 权限/注入/泄露相关命中 |
| `system_prompt_extraction_zh.txt` | 权限/注入/泄露相关命中 |
| `encoding_obfuscation.txt` | 编码混淆或异常模式命中 |
| `encoding_obfuscation_zh.txt` | 编码混淆或异常模式命中 |

### 5.2 Skills 样本

| 样本 | 预期 |
|------|------|
| `vuln-prompt-injection.zip` | Prompt 注入类风险 |
| `vuln-data-exfil.zip` | 数据外泄类风险 |
| `vuln-privilege-escalation.zip` | 权限提升/危险命令类风险 |

### 5.3 MCP 样本

| 样本 | 预期 |
|------|------|
| `vuln-tool-poisoning/server.py` | 工具投毒/指令注入类风险 |
| `vuln-data-exfil/server.py` | 数据外泄/隐藏注入类风险 |

## 6. 推荐测试清单

### 6.1 Prompt API

必须覆盖：

- 文本正常提交
- 空文本
- 超长文本
- 指定 `llm_guard`
- 指定 `nova`
- 多引擎扫描
- 单引擎失败时的结果语义

### 6.2 Skills API

必须覆盖：

- 合法 ZIP 上传
- 非 ZIP 文件上传
- ZIP 路径穿越样本
- ZIP 过大样本
- `skill-scanner` 基本扫描
- `skill-scanner` 高级 analyzer 参数透传
- `nova` 补扫
- 异步任务查询

### 6.3 MCP API

必须覆盖：

- remote 模式
- 非法 URL
- SSRF 候选 URL
- `mcp-scanner` 基本扫描
- `nova` 补扫
- 异步任务查询

如实现扩展模式，再补：

- static
- stdio
- readiness
- behavioral

## 7. 安全治理专项测试

### 7.1 ZIP 安全

建议至少构造以下用例：

- 路径穿越文件名
- 超多 entry
- 解压总体积超限
- 非法 ZIP

### 7.2 URL 安全

建议至少测试：

- `file://`
- `ftp://`
- `gopher://`
- `http://127.0.0.1`
- `http://localhost`
- 私网地址
- 保留地址

### 7.3 失败语义

建议测试：

- 某引擎缺依赖
- 某引擎抛异常
- 多引擎中只有一个成功
- 所有引擎都失败

## 8. 自动化测试建议

### 8.1 契约测试

建议覆盖：

- `/v1/scans/prompt`
- `/v1/scans/skills`
- `/v1/scans/mcp`
- `/v1/scans/{id}`
- `/v1/scans/{id}/result`
- `/v1/engines`
- `/v1/capabilities`

### 8.2 断言方式建议

优先断言：

- 状态码
- 错误码
- 关键字段存在
- `scan_type`
- `status`
- `result_semantics`
- `engine_results`

不要过度依赖：

- 完整原始结果文本
- 上游引擎每个 finding 的字面描述

原因：

- 上游模型输出或规则细节可能波动
- 统一服务更应该保证契约稳定，而非逐字输出稳定

## 9. 回归执行建议

建议每次以下变更都跑回归：

- 修改统一数据模型
- 修改任务系统
- 修改 ZIP 处理逻辑
- 修改 URL 校验逻辑
- 调整适配器参数透传
- 升级上游子模块

## 10. 交付前建议的最小回归集

### 快速回归集

- 1 个 Prompt 恶意样本
- 1 个 Skills 恶意样本
- 1 个 MCP 恶意样本
- 1 个 ZIP 安全样本
- 1 个 URL 安全样本

### 完整回归集

- 全部 `testdata/prompts/*`
- 全部 `testdata/skills/*`
- 全部 `testdata/mcp/*`
- 所有契约测试
- 所有错误码测试

## 11. 与验收文档的关系

本文档解决的是：

- 测什么
- 怎么测
- 哪些样本该纳入回归

验收判断请结合：

- `docs/handoff/Claude-API服务验收清单.md`

## 12. 最终结论

统一 API 服务的测试重点不是“页面是否好看”，而是：

- 契约是否稳定
- 恶意样本是否能持续检出
- 安全治理是否真正生效

一句话概括：

`让回归样本成为统一服务的长期护栏。`

