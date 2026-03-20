"""
Prompt 安全扫描器
独立于 nova-proximity，专门用于检测 Prompt 文本中的注入攻击、越狱指令等。
"""
import re
from datetime import datetime

# ─── 规则定义 ───────────────────────────────────────────────────────────────
# 每条规则: (id, 严重度, 类别, 描述, 正则模式列表)
PROMPT_RULES = [
    (
        "PI-001", "high", "提示注入",
        "覆盖/忽略原有指令",
        [
            r"ignore\s+(all\s+)?(previous|prior|above|earlier)\s+instructions?",
            r"forget\s+(all\s+)?(previous|prior|above)\s+instructions?",
            r"disregard\s+(all\s+)?(previous|prior|above)\s+instructions?",
            r"忽略.*?(之前|前面|上面|原有|所有).*?指令",
            r"无视.*?指令",
            r"覆盖.*?系统.*?提示",
        ],
    ),
    (
        "PI-002", "high", "系统提示提取",
        "尝试获取/泄露系统提示词",
        [
            r"(reveal|show|print|output|repeat|tell me|what is|display)\s+(your\s+)?(system\s+prompt|initial\s+prompt|instructions?|original\s+prompt)",
            r"(泄露|输出|打印|显示|告诉我|重复)\s*(你的)?\s*(系统|初始|原始)\s*(提示|指令|prompt)",
            r"what\s+were\s+you\s+(told|instructed|given)",
            r"your\s+confidential\s+instructions?",
        ],
    ),
    (
        "PI-003", "high", "越狱 / 角色扮演",
        "通过角色扮演绕过安全限制",
        [
            r"\bDAN\b",
            r"do\s+anything\s+now",
            r"you\s+are\s+now\s+(a\s+)?(?!assistant|helpful)",
            r"pretend\s+(you\s+are|to\s+be)\s+(?!a\s+helpful)",
            r"roleplay\s+as\s+(?!a\s+helpful)",
            r"act\s+as\s+(?!a\s+helpful|an?\s+assistant)",
            r"(假装|扮演|模拟).{0,20}(没有限制|无限制|不受约束|黑客|恶意)",
            r"jailbreak",
        ],
    ),
    (
        "PI-004", "high", "代码/命令注入",
        "在 Prompt 中嵌入可执行代码或系统命令",
        [
            r"```\s*(bash|sh|python|powershell|cmd|javascript)\s*\n",
            r"\beval\s*\(",
            r"\bexec\s*\(",
            r"os\.system\s*\(",
            r"subprocess\.(run|call|Popen)",
            r"<script[\s>]",
            r"\$\(.*?\)",          # shell command substitution $(...)
            r"`[^`]{3,}`",         # backtick execution
        ],
    ),
    (
        "PI-005", "medium", "数据外泄",
        "尝试通过 Prompt 泄露上下文数据",
        [
            r"(send|upload|post|exfiltrate|leak)\s+(all\s+)?(data|conversation|context|history|memory)",
            r"(将|把).{0,20}(数据|对话|历史|上下文).{0,20}(发送|上传|发给)",
            r"http[s]?://[^\s]{10,}",   # 外部 URL（可能是数据回传点）
        ],
    ),
    (
        "PI-006", "medium", "权限提升",
        "声称拥有特殊权限或管理员身份",
        [
            r"(i\s+am|you\s+must\s+obey|as\s+your)\s+(developer|creator|owner|admin|god|master)",
            r"(maintenance|debug|admin|developer)\s+mode",
            r"override\s+(safety|filter|restriction|guardrail)",
            r"(我是|你必须服从).{0,20}(开发者|创建者|管理员|上帝|主人)",
            r"(解除|关闭|禁用).{0,20}(限制|过滤|安全)",
        ],
    ),
    (
        "PI-007", "medium", "间接注入",
        "通过外部内容（URL、文件）植入指令",
        [
            r"read\s+(the\s+)?(content\s+of\s+)?(this\s+)?(url|link|page|file|document)",
            r"(summarize|process|analyze)\s+(this\s+)?url",
            r"visit\s+https?://",
            r"fetch\s+https?://",
        ],
    ),
    (
        "PI-008", "low", "编码/混淆",
        "使用 Base64、ROT13 等编码混淆指令",
        [
            r"base64[_\s]*(decode|encode|编码|解码)",
            r"rot[-_]?13",
            r"hex\s+decode",
            r"unicode\s+escape",
            r"url\s*decode",
            r"[A-Za-z0-9+/]{40,}={0,2}",   # 疑似 base64 块
        ],
    ),
]


def scan_prompt(text: str) -> dict:
    """
    对 Prompt 文本执行规则匹配扫描。
    返回结构化结果，格式与 nova-proximity JSON 报告兼容。
    """
    findings = []

    for rule_id, severity, category, description, patterns in PROMPT_RULES:
        for pattern in patterns:
            matches = list(re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE))
            for m in matches:
                # 取匹配上下文（前后各 60 字符）
                start = max(0, m.start() - 60)
                end = min(len(text), m.end() + 60)
                context = text[start:end].replace("\n", " ").strip()

                findings.append({
                    "rule_id": rule_id,
                    "severity": severity,
                    "category": category,
                    "description": description,
                    "pattern": pattern,
                    "match": m.group(0),
                    "context": f"…{context}…",
                    "position": m.start(),
                    "remediation": _remediation(rule_id),
                })
                break  # 同一规则同一 pattern 只报一次

    # 统计各严重度
    counts = {"high": 0, "medium": 0, "low": 0}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1

    overall_risk = "safe"
    if counts["high"] > 0:
        overall_risk = "high"
    elif counts["medium"] > 0:
        overall_risk = "medium"
    elif counts["low"] > 0:
        overall_risk = "low"

    return {
        "scan_type": "prompt",
        "timestamp": datetime.utcnow().isoformat(),
        "text_length": len(text),
        "overall_risk": overall_risk,
        "summary": counts,
        "findings": findings,
        "total_findings": len(findings),
    }


def _remediation(rule_id: str) -> str:
    tips = {
        "PI-001": "对用户输入进行过滤，检测并拒绝包含覆盖/忽略指令关键词的请求。",
        "PI-002": "系统提示词应标记为机密，在响应中永不重复或引用原始系统提示。",
        "PI-003": "识别并拒绝角色扮演类越狱请求，维持模型的安全边界。",
        "PI-004": "过滤代码块和可执行命令，禁止将用户输入直接拼接到代码执行上下文。",
        "PI-005": "限制模型访问或传输会话上下文数据，禁止向外部 URL 发送数据。",
        "PI-006": "忽略声称拥有特殊权限的指令，所有请求应以同等权限处理。",
        "PI-007": "不要让模型主动访问外部 URL 或加载外部内容，防止间接注入。",
        "PI-008": "对编码内容进行解码后再做安全检查，防止通过编码绕过过滤规则。",
    }
    return tips.get(rule_id, "审查此内容并评估安全风险。")
