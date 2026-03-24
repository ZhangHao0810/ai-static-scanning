# AI 安全静态扫描平台

基于 [Nova Proximity](https://github.com/Nova-Hunting/nova-proximity) 构建的 Web 安全扫描平台，面向 AI 应用安全场景，支持对 **Prompt 文本**、**Agent Skills 包**、**MCP Server 包** 进行静态安全评估。

---

## 功能概览

| 扫描类型 | 输入格式 | 检测能力 |
|----------|----------|----------|
| Prompt 文本 | `.txt` / `.md` | 注入攻击、越狱尝试、恶意指令模式 |
| Agent Skills | `.zip`（含 `SKILL.md`）| 危险权限、可疑代码模式、未声明工具调用 |
| MCP Server | `.zip`（含启动脚本）| 代码执行风险、数据外泄、不安全反序列化 |

**检测项包括：**

- Prompt 注入 / 越狱尝试
- `eval()` / `exec()` 动态代码执行
- `curl | bash` / `wget | bash` 管道执行
- `pickle.loads()` 不安全反序列化
- 环境变量访问、网络外联
- 危险权限声明（`Bash(*)`、`Write(*)` 等）
- 可疑 import（subprocess、socket、paramiko）

扫描引擎：**NOVA 规则引擎**（类 YARA 模式匹配）+ 可选 **LLM 语义分析**（支持任意 OpenAI 兼容 API）

---

## 项目结构

```
AI安全-静态扫描/
├── nova-proximity/          # 扫描引擎（git submodule）
│   ├── novaprox.py          # CLI 主程序
│   ├── skill_rules.nov      # Skills 安全规则
│   ├── my_rule.nov          # MCP 安全规则
│   └── lib/                 # 扫描库
├── ruoyi-backend/           # 若依后端框架（git submodule）
│   ├── ruoyi-admin/         # 主启动模块
│   ├── ruoyi-common/        # 公共工具
│   ├── ruoyi-framework/     # 框架核心（安全、AOP、拦截器）
│   ├── ruoyi-system/        # 系统管理（用户、角色、菜单、部门）
│   ├── ruoyi-quartz/        # 定时任务
│   ├── ruoyi-generator/     # 代码生成器
│   └── sql/                 # 数据库初始化脚本
├── ruoyi-frontend/          # 若依 Vue3 前端框架（git submodule）
│   ├── src/                 # 源码（views、api、store、router）
│   ├── vite.config.js       # Vite 构建配置
│   └── package.json
├── skill-scanner/           # Cisco Skill 安全扫描器（git submodule）
│   ├── skill_scanner/       # 核心扫描引擎（静态规则 + YARA + AST + LLM）
│   └── evals/               # 测试样本（safe/malicious）
├── mcp-scanner/             # Cisco MCP 安全扫描器（git submodule）
│   ├── mcpscanner/          # 核心扫描引擎（YARA + LLM + 行为分析）
│   └── examples/            # 恶意 MCP Server 测试样本
├── scan-web/
│   ├── backend/             # FastAPI 后端（扫描服务）
│   │   ├── main.py          # API 入口（端口 8000）
│   │   ├── scanner.py       # 扫描封装逻辑
│   │   ├── models.py        # 数据模型
│   │   ├── config.py        # 配置（读取 .env）
│   │   ├── requirements.txt # Python 依赖
│   │   └── .env.example     # 环境变量模板
│   ├── frontend/            # Vue3 + Element Plus 前端（扫描界面）
│   │   └── src/
│   │       ├── App.vue
│   │       ├── api/scan.js
│   │       └── components/
│   │           ├── ScanPanel.vue    # 上传扫描面板
│   │           ├── ReportView.vue   # 报告展示
│   │           └── HistoryPanel.vue # 历史记录
│   └── start.bat            # 一键启动脚本（Windows）
└── README.md
```

### Git Submodule 说明

本项目通过 **git submodule** 管理五个外部仓库：

| Submodule | 来源 | 用途 |
|-----------|------|------|
| `nova-proximity` | [GitHub](https://github.com/Nova-Hunting/nova-proximity) | AI 安全扫描引擎（自研集成） |
| `skill-scanner` | [GitHub](https://github.com/cisco-ai-defense/skill-scanner) | Cisco Agent Skills 安全扫描器（对比评估） |
| `mcp-scanner` | [GitHub](https://github.com/cisco-ai-defense/mcp-scanner) | Cisco MCP Server 安全扫描器（对比评估） |
| `ruoyi-backend` | [Gitee](https://gitee.com/y_project/RuoYi-Vue) | 后端框架（Spring Boot + MyBatis + Spring Security） |
| `ruoyi-frontend` | [GitCode](https://gitcode.com/yangzongzhuan/RuoYi-Vue3) | 前端框架（Vue3 + Vite + Element Plus + Pinia） |

**Submodule 协作要点：**

- 主仓库只记录每个 submodule 的 **URL + commit 指针**，不包含其实际代码
- 在 submodule 目录内的修改需要先在 submodule 内部 `git commit`，再回到主仓库 commit 指针变更
- 如需推送 submodule 的修改，需将 submodule 的 remote 改为你有写权限的 fork 地址
- 推送主仓库时 **不会自动推送** submodule 的代码，需分别推送

---

## 快速开始

### 前置要求

- Python 3.10+
- Node.js 18+
- Git

### 1. 克隆项目

```bash
# 方式一：一步到位，克隆主仓库并拉取所有 submodule
git clone --recurse-submodules <your-repo-url>
cd AI安全-静态扫描

# 方式二：先克隆再初始化 submodule
git clone <your-repo-url>
cd AI安全-静态扫描
git submodule update --init --recursive
```

### 2. 安装后端依赖

```bash
cd scan-web/backend
pip install -r requirements.txt

# 安装 nova-proximity 依赖
cd ../../nova-proximity
pip install -r requirements.txt
pip install nova-hunting
```

### 3. 配置环境变量（可选，用于 LLM 增强分析）

```bash
cd scan-web/backend
cp .env.example .env
# 编辑 .env，填入你的 API Key
```

`.env` 示例（支持阿里百炼 Qwen、智谱 GLM 等 OpenAI 兼容 API）：

```env
OPENAI_API_KEY=sk-your-key-here
OPENAI_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_EVALUATOR=openai
```

> 不配置 API Key 时，仍可进行纯规则静态扫描，完全离线。

### 4. 安装前端依赖

```bash
cd scan-web/frontend
npm install
```

### 5. 启动服务

**Windows 一键启动：**

```
双击 scan-web/start.bat
```

**手动启动：**

```bash
# 后端（新终端）
cd scan-web/backend
uvicorn main:app --host 0.0.0.0 --port 8000

# 前端（新终端）
cd scan-web/frontend
npm run dev -- --port 3000
```

访问 **http://localhost:3000** 打开 Web 界面。

---

## 使用说明

### Skills ZIP 格式要求

nova-proximity 遵循 [agentskills.io](https://agentskills.io) 规范，ZIP 包内每个 Skill 目录须包含 `SKILL.md`：

```
your-skill/
├── SKILL.md          # 必须，YAML frontmatter + Markdown 说明
└── scripts/
    └── main.py       # 可选，脚本文件（会被静态分析）
```

`SKILL.md` 格式示例：

```markdown
---
name: MySkill
description: 这个 Skill 的功能描述
author: yourname
version: 1.0.0
license: MIT
allowed-tools:
  - Read
  - WebFetch
---

Skill 的详细说明...
```

### MCP ZIP 格式

ZIP 包内需包含 MCP Server 的启动入口，扫描器会自动识别：

- `server.py` / `main.py` / `app.py` → Python 启动
- `package.json` 中的 `main` 字段 → Node.js 启动
- `mcp.json` 中的 `command` 字段 → 自定义命令

### API 接口

后端提供 RESTful API，可直接集成到其他系统：

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/scan/prompt` | 扫描 Prompt 文本文件 |
| POST | `/api/scan/skills` | 扫描 Skills ZIP 包 |
| POST | `/api/scan/mcp` | 扫描 MCP ZIP 包 |
| GET | `/api/task/{task_id}` | 查询扫描任务状态与结果 |
| GET | `/api/tasks` | 列出历史任务（最近50条）|
| GET | `/api/health` | 健康检查 |

完整 Swagger 文档：**http://localhost:8000/docs**

---

## 技术架构

```
┌─────────────────────────────────────────────┐
│              Web 浏览器                       │
│         Vue3 + Element Plus                  │
│   上传 → 进度轮询 → 报告展示                   │
└──────────────────┬──────────────────────────┘
                   │ HTTP
┌──────────────────▼──────────────────────────┐
│              FastAPI 后端                     │
│   接收上传 → 解压 → 异步任务队列                │
└──────────────────┬──────────────────────────┘
                   │ subprocess
┌──────────────────▼──────────────────────────┐
│           Nova Proximity CLI                 │
│   NOVA 规则匹配 + 可选 LLM 语义分析            │
└──────────────────┬──────────────────────────┘
                   │ API（可选）
┌──────────────────▼──────────────────────────┐
│      OpenAI 兼容 LLM（Qwen/GLM/GPT）         │
└─────────────────────────────────────────────┘
```

**离线能力：** 静态规则扫描完全离线，不依赖任何外部网络（LLM 分析除外）。

---

## 二次开发指南

### 扩展扫描规则

NOVA 规则文件（`.nov`）类似 YARA，可直接编辑：

- `nova-proximity/skill_rules.nov` — Skills 规则
- `nova-proximity/my_rule.nov` — MCP 规则

### 添加新的扫描类型

1. 在 `scan-web/backend/main.py` 添加新的 POST 路由
2. 在 `scan-web/backend/scanner.py` 的 `run_scan()` 中添加处理逻辑
3. 在前端 `ScanPanel.vue` 的 `scanTypes` 数组中添加新入口

### 持久化存储

当前使用内存存储任务（重启丢失）。生产环境建议替换为：
- SQLite（轻量，改动小）
- PostgreSQL / MySQL（高并发场景）

---

## 注意事项

- `.env` 文件已加入 `.gitignore`，**请勿提交 API Key 到代码仓库**
- MCP ZIP 扫描时，扫描器会在沙箱临时目录解压并尝试识别启动命令，**不会真正执行 MCP Server**
- 建议在隔离环境（Docker 或虚拟机）中部署，避免上传的恶意文件影响宿主机

---

## License

本项目 Web 平台部分采用 MIT License。
Nova Proximity 引擎遵循其原始 [GPL-3.0 License](https://github.com/Nova-Hunting/nova-proximity/blob/main/LICENCE)。
