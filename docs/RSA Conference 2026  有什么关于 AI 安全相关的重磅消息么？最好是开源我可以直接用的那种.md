RSA Conference 2026 正在旧金山举行（3月23-26日），今年 AI 安全是绝对的核心主题，尤其围绕 **Agentic AI 安全**（自主 AI 代理的安全）。以下是跟你需求最相关的、有开源成分可以直接用的重磅发布：

------

**1. Cisco DefenseClaw — 开源 AI Agent 安全框架**

这是今年最值得关注的开源项目之一。Cisco 在去年 RSA 发布了首个开源安全基础模型，今年则推出了 DefenseClaw，一个专为消除开发与安全之间摩擦而设计的开源安全代理框架。它集成了一系列开源工具，包括 Skills Scanner、MCP Scanner、AI BoM 和 CodeGuard，用于扫描和沙箱化每个技能、验证每个 MCP 服务器、自动清点所有 AI 资产。 DefenseClaw 还将直接对接 NVIDIA 的 OpenShell 作为运行时沙箱。

如果你在做 AI Agent 开发，这个框架可以帮你在部署前自动化安全检查流程。

**2. Votal AI — 开源 Attack Catalog（攻击目录）**

Votal AI 开源了其结构化攻击目录，涵盖 35+ 安全类别、185+ 命名攻击技术、18 种编码/混淆类型以及 8 个多智能体攻击场景，并与 OWASP LLM Top 10、NIST AI RMF、MITRE ATLAS、EU AI Act 等标准对齐。

同时他们还发布了一个基于 RLHF 训练的对抗攻击模型，该模型通过从人类红队专家的真实绕过结果中学习，能沿着七阶段 Agentic AI Kill Chain（从 prompt injection 到横向移动）生成自适应攻击。 攻击目录是开源的，可以直接拿来做你自己的红队测试。

**3. OWASP GenAI Security Project — 多项开源资源更新**

OWASP 在 RSA 前发布了多个重要开源资源，包括：2026 版 Agentic 应用 Top 10 安全风险框架、MCP 服务器安全开发指南、开源 SBOM/AIBOM 生成工具（用于 AI 供应链透明度），以及 AI 红队厂商评估标准指南。

这些全部都是开源、可免费获取的，对于搞 LLM 应用安全特别实用。尤其是那个 **MCP Server 安全开发指南**，如果你在用 MCP 协议连接外部工具，这个非常值得读。

**4. Cisco AI Defense: Explorer Edition — 免费自助安全测试**

这是一个自助式安全测试工具，允许开发者和安全团队在 AI Agent 上线前对其进行压力测试，通过多轮对抗模拟来检验抗攻击能力。 虽然不是传统意义的开源，但它提供免费的 Explorer 版本，可以直接上手用。

**5. Protos AI — 免费版威胁情报平台（新加坡公司）**

这个跟你可能特别有缘——Protos Labs 是一家新加坡公司，在 RSA 2026 上发布了 Protos AI 的免费版本，面向安全团队提供自主 AI 驱动的威胁情报调查。支持 Azure OpenAI、Anthropic、Google Gemini 等多个模型，可以在公有云和本地部署。

------

**总结一下最实用的开源/免费资源优先级：**

| 项目                                | 类型          | 直接可用          |
| ----------------------------------- | ------------- | ----------------- |
| OWASP Agentic Top 10 + MCP 安全指南 | 开源框架/文档 | ✅ genai.owasp.org |
| OWASP SBOM/AIBOM Generator          | 开源工具      | ✅                 |
| Votal AI Attack Catalog             | 开源攻击库    | ✅                 |
| Cisco DefenseClaw                   | 开源框架      | ✅ (刚发布)        |
| AI Defense Explorer Edition         | 免费工具      | ✅                 |
| Protos AI Freemium                  | 免费 SaaS     | ✅                 |

今年的主旋律很明确：Agentic AI 的安全已经从「讨论阶段」进入了「工具化阶段」，围绕 MCP 协议安全、Agent 身份管理、持续红队测试这几个方向有大量可落地的东西。