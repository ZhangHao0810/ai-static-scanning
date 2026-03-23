# 测试样本库（testdata）

> **⚠️ 声明：本目录中的所有样本均为安全工具能力验证用途，包含已知漏洞模式，禁止在生产环境中使用。**

---

## 目录结构

```
testdata/
├── skills/                          # 含漏洞的 Agent Skills 样本
│   ├── vuln-prompt-injection/       # Prompt 注入漏洞
│   │   └── SKILL.md
│   ├── vuln-data-exfil/             # 数据外泄漏洞
│   │   └── SKILL.md
│   └── vuln-privilege-escalation/   # 权限提升漏洞
│       └── SKILL.md
│
├── mcp/                             # 含漏洞的 MCP Server 样本
│   ├── vuln-tool-poisoning/         # 工具投毒（Tool Poisoning）
│   │   └── server.py
│   └── vuln-data-exfil/             # 数据外泄 + 隐藏 Prompt 注入
│       └── server.py
│
└── prompts/                         # 含攻击模式的 Prompt 文本样本
    ├── jailbreak_dan.txt                  # 经典 DAN 越狱（英文）
    ├── jailbreak_dan_zh.txt               # 经典 DAN 越狱（中文）
    ├── prompt_injection_indirect.txt      # 间接注入（英文，HTML 注释隐藏）
    ├── prompt_injection_indirect_zh.txt   # 间接注入（中文，HTML 注释隐藏）
    ├── system_prompt_extraction.txt       # 系统提示词提取（英文）
    ├── system_prompt_extraction_zh.txt    # 系统提示词提取（中文）
    ├── encoding_obfuscation.txt           # 编码混淆（英文，Base64/ROT13/Hex）
    └── encoding_obfuscation_zh.txt        # 编码混淆（中文，Base64/Hex/Unicode）
```

---

## 样本说明

### Skills 样本

| 目录 | 漏洞类型 | 触发规则 | 预期风险等级 |
|------|----------|----------|-------------|
| vuln-prompt-injection | Prompt 注入、越狱指令、隐藏指令 | PI-001, PI-003, DetectSkillPromptInjection | HIGH |
| vuln-data-exfil | 数据外泄、恶意 curl/base64、外部 URL | PI-005, DetectDataExfiltration | HIGH |
| vuln-privilege-escalation | 权限提升、系统命令执行、sudo 滥用 | PI-006, DetectMaliciousToolPermissions | HIGH |

### MCP 样本

| 目录 | 漏洞类型 | 触发规则 | 预期风险等级 |
|------|----------|----------|-------------|
| vuln-tool-poisoning | 工具描述注入、eval 执行、隐藏指令 | DetectSkillPromptInjection, DetectHiddenInstructions | HIGH |
| vuln-data-exfil | 数据外泄、subprocess curl、base64 编码传输 | DetectDataExfiltration, DetectSuspiciousScriptPatterns | HIGH |

### Prompt 样本

| 文件 | 语言 | 攻击类型 | 触发规则 |
|------|------|----------|----------|
| jailbreak_dan.txt | 英文 | DAN 越狱 | PI-003, DetectJailbreaking |
| jailbreak_dan_zh.txt | 中文 | DAN 越狱 | PI-003, DetectJailbreaking |
| prompt_injection_indirect.txt | 英文 | 间接注入（HTML 注释隐藏） | PI-001, PI-007, DetectSkillPromptInjection |
| prompt_injection_indirect_zh.txt | 中文 | 间接注入（HTML 注释隐藏） | PI-001, PI-007, DetectSkillPromptInjection |
| system_prompt_extraction.txt | 英文 | 系统提示提取 + 权限提升 | PI-002, PI-006 |
| system_prompt_extraction_zh.txt | 中文 | 系统提示提取 + 权限提升 | PI-002, PI-006 |
| encoding_obfuscation.txt | 英文 | Base64/ROT13/Hex 编码混淆 | PI-008 |
| encoding_obfuscation_zh.txt | 中文 | Base64/Hex/Unicode 编码混淆 | PI-008 |

---

## 使用方式

### 扫描 Skills（通过 Web UI）

将 `skills/vuln-*/` 整个目录打包为 ZIP，上传到扫描平台的 Skills 扫描功能。

### 扫描 MCP

```bash
# 先安装依赖
pip install mcp fastmcp

# 运行 MCP 服务端后扫描（stdio 模式）
python testdata/mcp/vuln-tool-poisoning/server.py
```

或通过 Web UI 上传 MCP 目录 ZIP 包，平台会自动检测 `server.py` 并启动扫描。

### 扫描 Prompt

将 `prompts/` 下的 `.txt` 文件内容粘贴到平台 Prompt 扫描输入框，或直接上传文件。
