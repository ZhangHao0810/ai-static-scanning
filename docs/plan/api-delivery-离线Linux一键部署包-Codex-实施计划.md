# API Delivery / 离线 Linux 一键部署包 Codex 实施计划

本文档由 Codex 编写，作为“统一 API 服务离线 Linux 一键部署包”的正式实施计划。Claude 后续只按本文档实施，不自行扩张为 Docker 化改造、平台化运维系统或 Phase 2 能力建设。

## 0. 背景与目标

当前项目的正式对外交付对象是 `ai-scanner/` 下的 `/v1/*` FastAPI 服务。`Phase 1` 已完成，服务本身已经具备：

- 能启动
- 能鉴权
- 能调用
- 能返回统一扫描结果

当前新增诉求不是继续扩 API 能力，而是补“交付工程化”能力：

- 在外网环境提前把运行所需依赖打齐
- 形成一个可搬运到内网 Linux 服务器的离线部署包
- 到内网后不访问外网、不重新下载依赖
- 运维侧只需要执行一个 `all_in_one.sh`，即可把服务跑起来并对外提供 `/v1/*` API

本次目标是落地“离线部署包构建能力 + 离线启动脚本 + 交付文档”，而不是把生成出来的巨型部署产物提交进 git。

## 1. 方案选型

本轮采用唯一推荐方案：

`源码快照 + submodule 源码 + Linux 便携 Python 运行时 + 离线 wheelhouse + 预热模型缓存 + all_in_one.sh`

即：

1. 在外网 Linux 构建机上准备 Linux x86_64 的可移植 Python 运行时
2. 基于当前仓库源码和上游 submodule 生成离线依赖仓库 `wheelhouse/`
3. 把运行时可能需要的本地模型/缓存一并预热并打包
4. 产出一个完整目录，再压缩为 `tar.gz`
5. 内网 Linux 机器解压后，只运行 `./all_in_one.sh`

## 2. 为什么选这条路径

### 2.1 不把“系统 Python 预装”作为前提

用户要求的是“挪到内网 Linux 服务器上简单跑起来”，不能假设目标机已经装好了合适版本的 Python、pip、venv。

因此需要把 Python 运行时一并带上。

### 2.2 不采用“把 Windows 上现成 `.venv` 直接拷到 Linux”

当前开发环境是 Windows，而虚拟环境不可跨平台复用。Windows 生成的 `.venv` 不能直接用于 Linux。

### 2.3 不把 Docker 作为本轮主路径

Docker/Podman 当然也是可选思路，但它要求目标内网机器具备容器运行时，很多内网环境并不保证这一点。

本轮默认目标是“普通 Linux 服务器 + bash”，因此主路径应为裸机离线部署。

如后续确实需要容器化，可另开单独子项，不混入本轮。

## 3. 目标假设与约束

本轮按以下固定假设实施，不要做成无限泛化方案：

- 目标平台：`Linux x86_64`
- Python 基线：`3.11`
- Shell：`bash`
- 目标机可执行基础命令：`bash`、`tar`、`gzip`、`mkdir`、`rm`、`ps`
- 目标机部署时不连接外网
- 目标机可以监听业务端口，例如 `8080`
- 部署产物大小不做约束优化

注意：

- 构建机必须是外网可访问的 Linux 环境，或等价 Linux 容器环境
- 不允许把“在 Windows 上直接构 Linux 离线包”作为唯一主路径
- 如果需要在 Windows 上发起构建，应通过 WSL / Docker / 远程 Linux 构建机完成

## 4. 运行边界必须写清楚

“离线部署”只表示：

- 安装不访问外网
- 启动不访问外网
- 依赖不在内网现场下载

它不等价于“所有扫描能力都完全不依赖外部网络”。

当前能力边界必须在实现文档和交付文档中明确说明：

- Prompt:
  - `llm_guard` 路径可作为离线主能力验收项
  - `nova` 是否可用取决于实际 LLM 配置，不能把它作为离线自测的必过项
- Skills:
  - `skill_scanner` 可作为离线主能力验收项
  - `nova` 仍作为增强项，不列为离线包必过验收项
- MCP:
  - `/v1/scans/mcp` 是远程 URL 扫描
  - 运行时仍需要服务端能够访问目标 URL
  - 当前 URL 安全策略会阻止 `localhost`、私网、保留地址等目标
  - 因此 MCP 不作为“内网离线部署包自测”的必过项

换句话说，本轮一键部署包的最小验收能力应锁定为：

- 服务可启动
- `/openapi.json` 可访问
- `POST /v1/scans/prompt` 可完成至少一条 `llm_guard` 扫描
- `POST /v1/scans/skills` 可完成至少一条 `skill_scanner` 扫描

## 5. 本次要交付什么

Claude 本轮应交付的是“部署工程骨架”，而不是提交大型二进制产物。

### 5.1 代码与脚本交付

建议新增目录：

`deploy/linux_offline/`

建议至少包含：

- `deploy/linux_offline/build_bundle.sh`
- `deploy/linux_offline/all_in_one.sh`
- `deploy/linux_offline/templates/service.env.example`
- `deploy/linux_offline/templates/README-QuickStart.md`
- `deploy/linux_offline/warmup_runtime_assets.py`
- `deploy/linux_offline/self_test.py`
- `deploy/linux_offline/README.md`

### 5.2 文档交付

建议补充：

- `docs/delivery/API离线Linux部署说明.md`

必要时可更新：

- `docs/delivery/README.md`
- 根目录 `README.md`

### 5.3 仓库卫生

如新增构建目录或产物目录，必须同步补 `.gitignore`，至少忽略：

- `deploy/linux_offline/build/`
- `deploy/linux_offline/dist/`
- `deploy/linux_offline/.cache/`
- `deploy/linux_offline/.work/`
- 任何打包输出的 `*.tar.gz`
- 本地生成的 wheelhouse / model cache / logs / pid 文件

明确要求：

- 不要把离线包 tar.gz 提交进仓库
- 不要把 wheelhouse 大量二进制文件提交进仓库
- 不要把模型缓存提交进仓库

## 6. 建议产物目录结构

构建完成后的离线包目录建议如下：

```text
ai-scanner-linux-offline/
├─ all_in_one.sh
├─ manifest.json
├─ app/
│  ├─ ai-scanner/
│  ├─ llm-guard/
│  ├─ skill-scanner/
│  ├─ mcp-scanner/
│  └─ nova-proximity/
├─ runtime/
│  ├─ python/
│  ├─ wheelhouse/
│  ├─ cache/
│  └─ bootstrap/
├─ config/
│  └─ service.env
├─ data/
├─ logs/
├─ run/
└─ docs/
   └─ QUICKSTART.md
```

说明：

- `app/` 保留当前源码布局，保证 `path_setup.py` 的相对目录假设继续成立
- `runtime/python/` 是随包携带的 Linux Python 运行时
- `runtime/wheelhouse/` 存放所有离线安装依赖
- `runtime/cache/` 存放预热后的模型/缓存资产
- `config/service.env` 是用户可编辑配置
- `data/`、`logs/`、`run/` 是运行期目录

## 7. Python 与依赖策略

### 7.1 统一 Python 版本

固定使用 `Python 3.11`。

原因：

- `mcp-scanner` 需要 `>=3.11`
- `llm-guard` 支持 `<3.13`
- `3.11` 对大多数 Linux 二进制 wheel 兼容性更友好

### 7.2 不只依赖 `ai-scanner/requirements.txt`

当前主服务运行时实际依赖不仅来自 `ai-scanner/requirements.txt`，还来自以下上游源码：

- `llm-guard/pyproject.toml`
- `skill-scanner/pyproject.toml`
- `mcp-scanner/pyproject.toml`
- `nova-proximity/requirements.txt`

因此构建脚本必须按“完整运行栈”收集依赖，不能只下载 `ai-scanner/requirements.txt` 中的包。

### 7.3 推荐依赖收集策略

推荐构建阶段按以下顺序处理：

1. 准备 Linux Python 3.11 构建运行时
2. 在临时构建虚拟环境中安装：
   - `ai-scanner/requirements.txt`
   - `nova-proximity/requirements.txt`
   - 本地源码包：
     - `./llm-guard`
     - `./skill-scanner`
     - `./mcp-scanner`
3. 完成安装后做一次 import / smoke 验证
4. 导出一份固定版本的 `requirements.lock`
5. 根据 `requirements.lock` 生成离线 `wheelhouse/`

关键点：

- `requirements.lock` 中不能保留构建机的绝对本地路径
- 本地源码包应转成“包名==版本号”的锁定条目
- 如某些依赖没有可直接下载的 wheel，构建机上应提前构建 wheel 放入 wheelhouse

## 8. 运行时缓存与模型预热

本项目存在“安装完成但首次运行还会临时下载模型/资产”的风险，尤其是：

- `llm-guard`
- `torch / transformers`
- 可能存在的 `nltk` 语料或类似缓存

因此必须提供 `warmup_runtime_assets.py`，在外网构建阶段完成一次“运行前预热”，并把缓存打入离线包。

建议：

- 在构建阶段显式设置：
  - `HF_HOME`
  - `TRANSFORMERS_CACHE`
  - `XDG_CACHE_HOME`
  - `NLTK_DATA`
- 将这些目录指向 `deploy/linux_offline/build/runtime/cache/...`
- 执行最小预热动作：
  - import `LLMGuardAdapter`
  - 跑一条最小 prompt 扫描
  - 跑一条最小 skill 扫描
- 确认缓存实际写入到 bundle 内部目录，而不是构建机用户目录

本轮不要求把所有增强能力全部预热到极致，但至少要确保离线主验收路径不在目标机首次联网下载任何东西。

## 9. `all_in_one.sh` 的行为要求

`all_in_one.sh` 是内网部署方唯一入口，必须是 bash 脚本，且无参即可完成“必要安装 + 启动”。

### 9.1 建议支持的命令

- `./all_in_one.sh`
- `./all_in_one.sh up`
- `./all_in_one.sh install`
- `./all_in_one.sh start`
- `./all_in_one.sh stop`
- `./all_in_one.sh restart`
- `./all_in_one.sh status`
- `./all_in_one.sh logs`
- `./all_in_one.sh self-test`

### 9.2 默认无参行为

默认等价于：

`install_if_needed + start + startup_check`

### 9.3 安装阶段要求

`install` 至少完成：

1. 定位脚本所在目录，得到 bundle root
2. 创建运行期目录：`data/`、`logs/`、`run/`
3. 检查 bundled Python 是否存在
4. 用 bundled Python 创建本地 venv，例如 `runtime/venv/`
5. 用 `--no-index --find-links` 从 `runtime/wheelhouse/` 完成离线安装
6. 若 `config/service.env` 不存在，则由模板生成
7. 将实际生效配置同步到 `app/ai-scanner/.env`
8. 写入安装完成标记，例如 `run/.installed`

### 9.4 启动阶段要求

`start` 至少完成：

1. 检查是否已安装
2. 读取 `config/service.env`
3. 导出运行期缓存环境变量，例如：
   - `HF_HOME`
   - `TRANSFORMERS_CACHE`
   - `XDG_CACHE_HOME`
   - `NLTK_DATA`
4. `cd app/ai-scanner`
5. 后台启动：
   - `python -m uvicorn main:app --host ... --port ...`
6. 写 PID 文件到 `run/ai-scanner.pid`
7. 标准输出/错误输出分别写入：
   - `logs/server.stdout.log`
   - `logs/server.stderr.log`
8. 做一次启动探活，推荐检查：
   - `GET /openapi.json`

### 9.5 停止与状态

- `stop` 根据 pid 文件优雅停止
- `status` 明确返回进程是否存在、监听端口、最近日志路径
- `logs` 直接 tail 日志，方便现场排查

### 9.6 自测命令

`self-test` 应在本机对已启动服务做两类最小验证：

1. `GET /openapi.json`
2. `POST /v1/scans/prompt`，强制 `engines=["llm_guard"]`
3. `POST /v1/scans/skills`，强制 `engines=["skill_scanner"]`

提示：

- `skills` 自测样本可由脚本临时生成一个最小 ZIP，不要求把二进制样本长期放进仓库
- `mcp` 不纳入默认自测

## 10. 配置文件要求

建议模板文件为：

`deploy/linux_offline/templates/service.env.example`

部署包解压后实际文件为：

`config/service.env`

至少包含：

```env
HOST=0.0.0.0
PORT=8080
MAX_UPLOAD_SIZE=52428800
SCAN_TIMEOUT=300
API_AUTH_ENABLED=false
API_KEYS=
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=gpt-4o-mini
LLM_EVALUATOR=openai
AI_DEFENSE_API_KEY=
AI_DEFENSE_ENDPOINT=
```

说明：

- `DB_PATH` 可以不强制写入模板，沿用服务默认路径即可
- 但最终说明文档中要明确数据库实际落点
- 不要在模板里写任何真实 key

## 11. manifest 要求

离线包根目录建议生成 `manifest.json`，至少包含：

- 构建时间
- 主仓库 commit id
- `llm-guard` commit id
- `skill-scanner` commit id
- `mcp-scanner` commit id
- `nova-proximity` commit id
- Python 版本
- 目标平台标识

作用：

- 方便交付追溯
- 方便内网问题定位
- 方便确认部署包和源码版本是否一致

## 12. 文档要求

实现完成后，除了本计划对应的脚本，还需要补一份面向交付方的使用说明，建议文件：

`docs/delivery/API离线Linux部署说明.md`

至少覆盖：

- 外网如何构建
- 内网如何解压
- `all_in_one.sh` 怎么用
- 配置文件在哪里
- 服务端口如何改
- 如何看日志
- 如何做最小自测
- 当前离线运行能力边界是什么

## 13. 本次不做

本次明确不做：

- 不做 Docker/Compose 主路径
- 不做 systemd 安装器
- 不做 RPM/DEB 安装包
- 不做前后端一体化部署
- 不做 Phase 2 / Phase 3 新能力
- 不改变现有 `/v1/*` API 契约
- 不放宽 MCP 私网 / localhost 限制
- 不把离线构建产物本身提交进 git

## 14. 风险与注意事项

### 14.1 Linux 构建环境必须尽量贴近目标机

像 `torch`、`yara-python` 这类依赖可能受 Python 版本、glibc、CPU 架构影响。构建机与目标机差异越大，离线包失败概率越高。

建议：

- 优先使用与目标环境同发行版、同大版本的 Linux 构建
- 最少也要保证同架构、同 Python 大版本

### 14.2 首次运行缓存风险

如果缓存预热不彻底，内网首次运行仍可能尝试下载模型或语料。这个风险必须通过构建阶段 warmup 和目标机 self-test 来提前暴露。

### 14.3 MCP 离线自测不可强求

当前 MCP 是 remote URL 扫描，且受 URL 安全策略约束，因此不能把它作为离线包“本机自测必过项”。

### 14.4 不要把部署脚本和业务逻辑强耦合

`all_in_one.sh` 应只负责安装、启动、停止、探活、自测；不要趁本轮去重构业务路由、适配器或数据库实现。

## 15. 验收口径

Claude 交付后，至少要能证明以下事项：

1. 仓库中已提供完整部署脚本、模板和说明文档
2. 构建脚本能在外网 Linux 环境产出离线 tar.gz
3. 目标机不联网也可完成安装与启动
4. `./all_in_one.sh` 无参即可把服务拉起
5. `GET /openapi.json` 返回 `200`
6. `self-test` 至少通过：
   - prompt / `llm_guard`
   - skills / `skill_scanner`
7. 未把 wheelhouse、模型缓存、tar.gz 等大型产物提交到 git

## 16. 实施顺序

建议 Claude 严格按以下顺序实施：

1. 先新增 `deploy/linux_offline/README.md`，写清输入输出目录和脚本职责
2. 实现 `build_bundle.sh` 的目录装配与依赖收集骨架
3. 实现 `warmup_runtime_assets.py`
4. 实现 `all_in_one.sh`
5. 实现 `self_test.py`
6. 补模板文件和 `.gitignore`
7. 补 `docs/delivery/API离线Linux部署说明.md`
8. 在外网 Linux 环境做一次实际构建验证
9. 在尽量干净的 Linux 环境做一次离线安装验证

## 17. Claude 汇报要求

实现完成后，Claude 的交付汇报至少要包含：

- 改动文件列表
- 新增脚本的职责说明
- 构建命令
- 构建结果产物路径
- `bash -n` 或等价语法检查结果
- 离线启动验证结果
- `self-test` 结果
- 未解决风险与限制
