# ai-scanner 离线部署包 — 快速启动

## 系统要求

- OS：Linux x86_64
- 基础命令：`bash` `tar` `gzip` `mkdir` `ps` `kill` `curl`
- 无需安装 Python、pip、Docker 或其他运行时

---

## 一键启动（推荐）

```bash
# 1. 解压部署包
tar xzf ai-scanner-linux-offline-YYYYMMDD.tar.gz
cd ai-scanner-linux-offline

# 2. 一键安装并启动
./all_in_one.sh
```

首次运行会自动完成：创建虚拟环境 → 离线安装依赖 → 生成配置文件 → 启动服务 → 探活

---

## 修改配置

```bash
# 编辑配置（按需修改端口、鉴权等）
vi config/service.env

# 重启服务使配置生效
./all_in_one.sh restart
```

关键配置项：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `PORT` | `8080` | 服务监听端口 |
| `HOST` | `0.0.0.0` | 监听地址 |
| `API_AUTH_ENABLED` | `false` | 是否开启 API Key 鉴权 |
| `API_KEYS` | 空 | API Key 列表（逗号分隔） |
| `LLM_API_KEY` | 空 | LLM 接入 Key（默认示例为智谱 GLM） |
| `LLM_BASE_URL` | `https://open.bigmodel.cn/api/paas/v4/` | LLM 接入地址（默认示例为智谱 GLM OpenAI 兼容入口） |
| `LLM_API_VERSION` | 空 | Azure / 部分网关需要的 API 版本 |
| `LLM_MODEL` | `glm-4-flashx-250414` | 共享 LLM 模型名（skills / mcp / nova 共用） |
| `LLM_EVALUATOR` | `openai` | nova 使用的 evaluator 类型；智谱 GLM 这类 OpenAI 兼容网关保持 `openai` |

---

## 常用命令

```bash
./all_in_one.sh status     # 查看运行状态
./all_in_one.sh logs       # 实时查看日志（Ctrl+C 退出）
./all_in_one.sh stop       # 停止服务
./all_in_one.sh restart    # 重启服务
./all_in_one.sh self-test  # 执行验收自测
./all_in_one.sh help       # 帮助
```

---

## 验收自测

```bash
./all_in_one.sh self-test
```

自测通过标准：
- `GET /openapi.json` → 200
- `POST /v1/scans/prompt`（llm_guard 引擎）→ 完成
- `POST /v1/scans/skills`（skill_scanner 引擎）→ 完成

---

## API 快速验证

```bash
# 检查服务是否存活
curl http://localhost:8080/openapi.json | head -5

# Prompt 请求体字段以 /openapi.json 为准，当前使用 `text`，不是 `prompt`
# 同步 Prompt 扫描（llm_guard 引擎）
curl -X POST http://localhost:8080/v1/scans/prompt \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello world", "engines": ["llm_guard"]}'

# 异步 ZIP 扫描（skill_scanner 引擎）
curl -X POST http://localhost:8080/v1/scans/skills \
  -F "file=@your_skill.zip" \
  -F "engines=skill_scanner"
# → 返回 scan_id，通过下面接口查询结果
curl http://localhost:8080/v1/scans/<scan_id>/result
```

---

## 日志位置

```
logs/server.stdout.log   # 主日志
logs/server.stderr.log   # 错误日志
run/ai-scanner.pid       # 进程 PID
data/scans.db            # 扫描任务数据库
```

---

## 离线能力边界

| 扫描路径 | 离线可用 | 说明 |
|----------|----------|------|
| `prompt` / `llm_guard` | **是** | 模型已预热，不出网 |
| `skills` / `skill_scanner` | **是** | 纯本地静态分析 |
| `prompt` / `nova` | 取决于配置 | 需要内网 LLM 接入点 |
| `mcp` | 需要外网 | 远程 URL 扫描，内网自测不强求 |

---

## 构建信息

参见同目录的 `manifest.json` 查看构建时间和代码版本。
