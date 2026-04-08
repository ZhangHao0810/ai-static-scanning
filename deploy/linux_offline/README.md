# deploy/linux_offline — 离线 Linux 一键部署包工程骨架

本目录包含"外网构建、内网 Linux 裸机离线部署"所需的全部脚本与模板。

目标平台：**Linux x86_64 / Python 3.11 / bash**

---

## 目录结构

```
deploy/linux_offline/
├─ README.md                     ← 本文件：职责总览
├─ build_bundle.sh               ← 外网 Linux 构建机：打离线包 tar.gz
├─ constraints-torch-cpu.txt     ← build_bundle.sh 渲染的 CPU-only torch 约束模板
├─ all_in_one.sh                 ← 目标机唯一入口：install / start / stop / …
├─ warmup_runtime_assets.py      ← 构建阶段：预热 llm_guard / skill_scanner 缓存
├─ self_test.py                  ← 目标机自测：openapi + prompt + skills
├─ logs/                         ← 构建日志目录（gitignore，不提交）
├─ templates/
│  ├─ service.env.example        ← 配置模板（不含真实 key）
│  └─ README-QuickStart.md       ← 随离线包附带的运维快速指引
├─ build/                        ← 构建工作目录（gitignore，不提交）
└─ dist/                         ← 构建产出目录（gitignore，不提交）
```

---

## 脚本职责一览

### build_bundle.sh（外网 Linux 构建机执行）

**输入**：
- 当前仓库源码（含 4 个 submodule：llm-guard、skill-scanner、mcp-scanner、nova-proximity）
- 外网可访问（需下载 Python 运行时 + pip 依赖）

**输出**：
- `deploy/linux_offline/dist/ai-scanner-linux-offline-YYYYMMDD.tar.gz`
- `deploy/linux_offline/logs/build_bundle-YYYYMMDD-HHMMSS.log`

**执行步骤**：
1. 验证平台（Linux x86_64）
2. 下载 python-build-standalone Python 3.11 运行时
3. 创建临时安装 venv，安装全量依赖
4. 对 `torch` 默认施加 CPU-only 约束，避免解析整套 CUDA wheel
5. 运行 `warmup_runtime_assets.py` 预热缓存
6. 导出 `requirements.lock`，生成离线 `wheelhouse/`
7. 组装 bundle 目录（app/ + runtime/ + config/ + manifest.json）
8. 压缩为 tar.gz

**执行方式**：
```bash
cd <repo-root>
bash deploy/linux_offline/build_bundle.sh
```

**日志说明**：
- 构建日志默认同时输出到终端与文件
- 默认日志路径：`deploy/linux_offline/logs/build_bundle-YYYYMMDD-HHMMSS.log`
- 如 SSH 会话中断，可重新登录后继续追踪最新日志

```bash
tail -f deploy/linux_offline/logs/build_bundle-*.log
```

---

### all_in_one.sh（目标机执行，内网离线）

**输入**：
- 解压后的 bundle 目录（`ai-scanner-linux-offline/`）

**支持的命令**：

| 命令 | 说明 |
|------|------|
| `./all_in_one.sh` | 无参：等价于 `up` |
| `./all_in_one.sh up` | 按需安装 → 启动 → 探活 |
| `./all_in_one.sh install` | 创建 venv、离线安装依赖、生成配置 |
| `./all_in_one.sh start` | 后台启动 uvicorn 服务 |
| `./all_in_one.sh stop` | 停止服务（读 PID 文件）|
| `./all_in_one.sh restart` | stop → start |
| `./all_in_one.sh status` | 显示进程状态、端口、日志路径 |
| `./all_in_one.sh logs` | tail 服务日志 |
| `./all_in_one.sh self-test` | 执行最小可用验收自测 |

---

### warmup_runtime_assets.py（构建阶段执行）

**用途**：在外网构建阶段强制触发 llm_guard / skill_scanner 的模型/缓存下载，
将缓存写入 bundle 内 `runtime/cache/`，确保目标机离线运行不出网。

**执行方式**（由 build_bundle.sh 调用）：
```bash
python deploy/linux_offline/warmup_runtime_assets.py \
    --bundle-root deploy/linux_offline/build/work/ \
    --app-root <repo-root>
```

---

### self_test.py（目标机执行）

**用途**：对已启动服务做最小验收自测，验证离线运行能力。

**测试项**：
1. `GET /openapi.json` → 200
2. `POST /v1/scans/prompt` with `engines=["llm_guard"]`
3. `POST /v1/scans/skills` with `engines=["skill_scanner"]`（动态生成最小 ZIP）

**执行方式**（由 all_in_one.sh self-test 调用，也可手动执行）：
```bash
runtime/venv/bin/python self_test.py --base-url http://localhost:8080
```

---

## 离线包内部目录结构（构建产出）

```
ai-scanner-linux-offline/
├─ all_in_one.sh             ← 唯一入口脚本
├─ self_test.py              ← 自测脚本
├─ manifest.json             ← 构建元信息（时间、commit ID 等）
├─ app/
│  ├─ ai-scanner/            ← 主服务源码
│  ├─ llm-guard/             ← submodule 源码
│  ├─ skill-scanner/         ← submodule 源码
│  ├─ mcp-scanner/           ← submodule 源码
│  └─ nova-proximity/        ← submodule 源码
├─ runtime/
│  ├─ python/                ← Linux 便携 Python 3.11 运行时
│  ├─ wheelhouse/            ← 离线依赖 wheel 包
│  ├─ venv/                  ← install 后创建（首次运行生成）
│  └─ cache/                 ← 预热的模型/缓存资产
├─ config/
│  └─ service.env            ← 可编辑配置（首次 install 从模板生成）
├─ data/                     ← 运行期数据目录（SQLite DB 等）
├─ logs/                     ← 服务日志
│  ├─ server.stdout.log
│  └─ server.stderr.log
├─ run/                      ← PID 文件、安装标记
│  ├─ ai-scanner.pid
│  └─ .installed
└─ docs/
   └─ QUICKSTART.md          ← 随包快速指引
```

---

## 离线运行能力边界

| 能力 | 离线可用 | 说明 |
|------|----------|------|
| `POST /v1/scans/prompt`（llm_guard） | **可以** | 模型缓存已打包，不出网 |
| `POST /v1/scans/skills`（skill_scanner） | **可以** | 纯本地静态分析 |
| `POST /v1/scans/prompt`（nova 引擎） | 取决于配置 | 需要 LLM API，若内网不可访问则失败 |
| `POST /v1/scans/mcp` | 需要外网 | 是远程 URL 扫描，内网自测不强求 |

最小离线验收项：llm_guard + skill_scanner 两条路径。

---

## 风险提示

1. **nova-hunting 包**：若不在 PyPI，build_bundle.sh 会自动从 nova-proximity/ 源码构建 wheel。
2. **torch profile**：当前默认按 CPU-only wheel 构建，以避免把整套 CUDA wheel 带入交付包；如未来确需恢复默认解析，可显式设置 `BUILD_TORCH_PROFILE=default`。
3. **yara-python vs yara-x**：两个不同包，均已包含在依赖收集中。
4. **构建机平台**：建议与目标机同发行版、同 glibc 版本，以确保 wheel 兼容。
5. **python-build-standalone 下载**：需访问 GitHub releases，构建机需有外网。
