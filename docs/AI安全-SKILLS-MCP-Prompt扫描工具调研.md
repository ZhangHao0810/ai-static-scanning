# AI 安全 · 大模型安全：SKILLS / MCP / Prompt 扫描工具调研

> 调研背景：大模型安全（尤其是 Agent 时代）中，**Skills**（Agent Skills / Claude Skills，可复用能力包，通常是 SKILL.md + 流程模板）、**MCP**（Model Context Protocol，Anthropic 主导的开源协议，用于 AI 安全连接外部工具 / 数据 / 资源）和 **Prompt**（基础提示词及注入风险）是当前热门攻击面。这些组件引入了**新供应链风险**：Skills 易被 Prompt Injection 或恶意代码污染、MCP 服务器可能暴露敏感工具 / 权限、Prompt 易被越狱 / 注入。
>
> 好消息是，已有**多个开源扫描工具 / 系统**专门针对它们，支持检测 Prompt Injection、Jailbreak、恶意代码执行、数据外泄、权限滥用、供应链投毒等，可直接 Fork 二开。

---

## 一、工具全景对比

| 工具 | 能力层次 | 覆盖范围 | 技术栈 | License | 上手难度 | 活跃度 |
|------|----------|----------|--------|---------|----------|--------|
| Nova Proximity | 协议/工具层 + Prompt 层 | MCP + Skills + Prompt | Python | GPL-3.0 | ★★★ 中等 | ⭐⭐⭐ 活跃 |
| Cisco MCP Scanner | 协议/工具层 | MCP | Python | 开源 | ★★★★ 较高 | ⭐⭐⭐ 企业级 |
| Cisco Skill Scanner | 协议/工具层 | Skills | Python | 开源 | ★★★★ 较高 | ⭐⭐⭐ 企业级 |
| Snyk Agent Scan | 协议/工具层 | MCP + Skills | Python | 开源 | ★★★ 中等 | ⭐⭐ 活跃 |
| agent-security-scanner-mcp | 协议/工具层 + 代码层 | MCP + 静态代码 | Node.js | 开源 | ★★★★★ 高 | ⭐⭐ 活跃 |
| LLM Guard | Prompt/应用层 | Prompt | Python | MIT | ★★ 低 | ⭐⭐⭐ 成熟 |
| Promptfoo | Prompt/应用层 | Prompt + LLM App | Node.js | MIT | ★★ 低 | ⭐⭐⭐ 成熟 |

> **能力层次说明**：
> - **协议/工具层**：针对 MCP 协议、Agent Skills 结构进行扫描，Cisco 双件套各守一端，合用可构成完整覆盖。
> - **Prompt/应用层**：LLM Guard 和 Promptfoo 专注于此，Promptfoo 还延伸至 LLM App 端到端测试，是这一层次功能最完善的。
> - **agent-security-scanner-mcp** 定位特殊，在 MCP 扫描基础上叠加了静态代码分析（AST/taint）。

---

## 二、重点工具详情

### 1. Nova Proximity（最推荐：直接针对 MCP + Skills + Prompt 的全能扫描器）

- **GitHub**: https://github.com/fr0gger/proximity（或 Nova-Hunting/nova-proximity）
- **核心功能**：
  - 扫描 MCP 服务器：自动发现 Tools、Prompts、Resources，支持参数 / 注解分析（readOnly、destructive 等）
  - 扫描 Agent Skills：结构、权限、代码模式分析
  - **Prompt 安全**：内置检测 Prompt Injection、Jailbreak（"ignore instructions"、"forget your instructions" 等）、语义恶意
  - NOVA 规则引擎（自定义规则语言，支持 keyword + semantic + LLM 判断），检测代码执行（exec/subprocess）、数据外泄（curl/base64）、不安全反序列化、权限问题等
  - 输出：JSON / Markdown 报告 + 修复建议
- **语言**：Python（纯净，易扩展）
- **License**：GPL-3.0（可商业二开，注意合规）
- **Stars**：约 287+，活跃
- **用法示例**：
  ```bash
  python novaprox.py http://your-mcp-server:8000 -n -r your_rule.nov
  python novaprox.py --skill /path/to/skill.md
  ```
- **为什么适合二开**：直接覆盖 **SKILLS、MCP、Prompt** 三者，规则可自定义扩展成企业级扫描平台，支持 Ollama 本地 LLM 评估，无需闭源 API。

---

### 2. Cisco MCP Scanner + Cisco Skill Scanner（企业级，Cisco 官方开源，双工具组合）

- **MCP Scanner**：https://github.com/cisco-ai-defense/mcp-scanner
  - 专扫 MCP 服务器 / 工具：用 YARA 规则 + LLM-as-a-Judge + Cisco AI Defense 引擎，检测恶意工具、威胁
- **Skill Scanner**：https://github.com/cisco-ai-defense/skill-scanner
  - 专扫 Agent Skills：静态 + 行为 + LLM 分析，重点 Prompt Injection、数据外泄、恶意代码模式
- **语言**：Python
- **特点**：多引擎（静态 + 语义），适合大规模扫描 GitHub-hosted Skills，已集成到 AI Agent 供应链安全场景
- **注意**：面向企业环境，配置门槛相对高；两款工具单独使用覆盖面窄，建议组合使用
- **二开价值**：可 Fork 组合成统一系统，添加自定义规则或 UI

---

### 3. Snyk Agent Scan（MCP + Skills 库存 + 扫描一体）

- **GitHub**: https://github.com/snyk/agent-scan
- **功能**：自动发现 MCP 配置、Agent Skills、harnesses；扫描 Prompt Injection、敏感数据处理、恶意 payload（自然语言隐藏）
- 支持 Claude Code、Cursor、Windsurf 等生态
- **特点**：库存管理 + 扫描，适合产品中做"Agent 组件审计"功能

---

### 4. agent-security-scanner-mcp（MCP 集成式扫描器，AI 编码助手专用）

- **GitHub**: https://github.com/sinewaveai/agent-security-scanner-mcp
- **功能**：作为 MCP Server 暴露给 Claude / Cursor 等 Agent；扫描代码漏洞、Prompt Injection 防火墙、幻觉包（hallucinated packages）、AST / taint 分析（400+ 规则，支持 12 语言）
- 支持 CLI / MCP 双模式，自动修复
- **语言**：Node.js + MCP
- **为什么适合**：可直接二开为"安全 MCP 工具"，让用户 Agent 在编码时实时扫描 Skills / Prompt 风险
- **注意**：文档相对匮乏，是七款工具中入门难度最高的

---

### 5. Prompt 专用补充工具

| 工具 | GitHub | 特点 |
|------|--------|------|
| LLM Guard | https://github.com/protectai/llm-guard | 开源 Prompt Injection / Toxicity Scanner，支持自定义扫描器，可无缝集成到 Skills / MCP 流程 |
| Promptfoo | https://github.com/promptfoo/promptfoo | 测试 + 扫描 Prompt / LLM App 漏洞，有 GitHub Action 版，适合 CI/CD 二开 |

---

## 三、选型速查

根据实际需求快速定位工具：

| 场景 | 推荐工具 | 原因 |
|------|----------|------|
| 只关心 Prompt 安全 | Promptfoo 或 LLM Guard | MIT 许可、文档完善、社区成熟、生产验证充分，上手最快 |
| 需要保护整个 Agent 工具链（开源项目） | Nova Proximity | 同时覆盖 MCP + Skills + Prompt，GPL-3.0，规则灵活可扩展 |
| 需要保护整个 Agent 工具链（企业环境） | Cisco MCP Scanner + Cisco Skill Scanner | 企业级稳定性，两者合用可构成完整防护 |
| 已在 Snyk 体系内 | Snyk Agent Scan | 可无缝接入现有 Snyk 工作流 |
| 需要在 Agent 编码阶段实时检测 | agent-security-scanner-mcp | MCP 协议原生集成，支持 IDE/Agent 内调用，但文档较少 |

> **License 注意**：Nova Proximity 为 GPL-3.0，商业闭源产品若直接嵌入需谨慎评估合规风险；Promptfoo / LLM Guard 的 MIT 许可在商业场景下更友好。

---

## 四、二开建议与产品落地路径

### 推荐路径

```
Fork Nova Proximity（规则最灵活）
  +  Cisco Skill Scanner（企业级 Skills 检测）
  → 合并成统一 CLI / Web 平台
  → 添加 Web UI + 报告生成 + 自定义规则
  → 集成到 CI/CD 或 SaaS 产品
```

### 功能模块规划

| 模块 | 对应工具 | 说明 |
|------|----------|------|
| Prompt 扫描 | Nova Proximity + LLM Guard | 注入 / 越狱 / 语义检测 |
| Skills 扫描 | Nova Proximity + Cisco Skill Scanner | 结构 / 权限 / 代码模式 |
| MCP 扫描 | Nova Proximity + Cisco MCP Scanner | 工具枚举 / 权限分析 / 恶意检测 |
| CI/CD 集成 | Promptfoo + 自定义 | 提交前自动扫描 |
| 报告输出 | 统一 JSON / HTML | 修复建议 + 风险评分 |

### 技术选型建议

- **规则引擎**：NOVA（.nov 文件，keyword + semantic + LLM 三层）优于 YARA（纯文本匹配）
- **LLM 后端**：支持 Ollama 本地化，无需依赖 OpenAI API（可用 Qwen / DeepSeek 替代）
- **License 注意**：GPL-3.0 需要开源修改部分；若需闭源商业化，考虑重写规则引擎层

---

## 五、参考资料

- [OWASP LLM Top 10](https://owasp.org/www-project-top-10-for-large-language-model-applications/)
- [MCP 官方规范](https://spec.modelcontextprotocol.io/)
- Awesome-MCP-ZH
- GhostWolfLab/AI_Security_Top（MCP / Skill 安全文档）
- [Agent Skills 格式规范](https://skills.sh)
