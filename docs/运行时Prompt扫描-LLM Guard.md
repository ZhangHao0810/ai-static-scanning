### LLM Guard 是什么定位

LLM Guard 坐在你的应用和语言模型之间，对用户 Prompt 进入模型前运行 15 个输入扫描器，对模型输出返回用户前运行 20 个输出扫描器。每个扫描器处理一种特定风险，扫描器是模块化的，可以独立配置。 [AppSec Santa](https://appsecsanta.com/llm-guard)

关键词是**"坐在中间"**——它是一个**实时流量拦截层**，每一条用户输入都要过这道关卡。

它的能力包括：匿名化 PII（个人信息）、脱敏 Secrets、对抗提示注入和越狱攻击，并可针对具体 LLM 使用场景定制。 [Protect AI](https://protectai.com/llm-guard)

------

### 两者的本质区别

|          | NOVA（in Proximity）       | LLM Guard                       |
| -------- | -------------------------- | ------------------------------- |
| 扫描时机 | **部署前**，静态审查       | **运行时**，实时拦截            |
| 扫描对象 | MCP 工具描述 / Skills 文件 | 用户 Prompt / 模型输出          |
| 规则方式 | 自定义 `.nov` 规则文件     | 内置专用扫描器模块              |
| 输出     | 告警报告 + 修复建议        | 放行 / 拦截 + 风险分数          |
| 额外能力 | 无                         | PII 脱敏、毒性过滤、URL 检测... |
| 使用场景 | 安全审计、部署准入         | 生产环境实时防护                |

LLM Guard 的提示词注入扫描器是专门为对抗 LLM 注入攻击设计的，针对用户输入而设计，不推荐用于系统提示词。 [Protectai](https://protectai.github.io/llm-guard/input_scanners/prompt_injection/)

------

### LLM Guard 为什么在 Prompt 扫描上更强

它有 15 个输入扫描器，覆盖面远超 NOVA 的安全检测——除了提示注入，还有 PII 匿名化、毒性过滤、Secrets 检测、禁止话题、不可见字符检测等。 [AppSec Santa](https://appsecsanta.com/llm-guard)

其中不可见文本扫描器能检测并移除攻击者藏在提示词里的零宽 Unicode 字符——这类隐藏指令能绕过简单过滤器，LLM Guard 会标记并清除这些字符后再转发。 [GitConnected](https://levelup.gitconnected.com/inside-llm-guard-the-ultimate-toolkit-for-secure-language-ai-0539f4375c87)

------

### 所以两者的关系是

```
用户 Prompt
    ↓
[LLM Guard]  ← 实时拦截层，适合 Prompt 扫描
    ↓
  LLM 模型
    ↑
[NOVA Proximity]  ← 部署前审计，适合 MCP/Skills 扫描
```

**一句话：** LLM Guard 守的是"运行时的输入/输出通道"，NOVA 守的是"部署前的工具/技能供应链"。理想情况下两者配合使用，各司其职。