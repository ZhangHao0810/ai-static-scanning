# API Delivery / 离线 Linux 一键部署包 Codex 开工说明与审查要求

本文档用于约束 Claude 开工范围，并作为后续 Codex 复审本轮实现的依据。

## 1. 唯一实施依据

Claude 本轮唯一正式实施依据为：

- `docs/plan/api-delivery-离线Linux一键部署包-Codex-实施计划.md`

如与历史 session 记忆、口头理解或临时想法冲突，以该文档为准。

## 2. 你当前承担的角色

Claude = 严格按 Codex 计划实施离线部署工程的执行者。

本轮你负责：

- 按计划补部署脚本
- 按计划补模板与交付文档
- 做构建验证与离线验证
- 提交 code commit

本轮你不负责：

- 重写部署方案
- 擅自改动业务 API 契约
- 把 Phase 2/3 能力揉进本轮
- 提交 docs 基线规划类变更之外的大量无关改动

## 3. 开工前必须先确认的事实

开工前以仓库现状为准，至少确认：

- 当前正式服务目录是 `ai-scanner/`
- 当前正式对外 API 是 `/v1/*`
- `path_setup.py` 依赖以下 sibling 目录：
  - `llm-guard/`
  - `skill-scanner/`
  - `mcp-scanner/`
  - `nova-proximity/`
- 目标不是继续开发扫描能力，而是做离线 Linux 交付工程

## 4. 本轮允许改动的范围

允许：

- 新增 `deploy/linux_offline/` 及其脚本、模板、说明
- 更新 `.gitignore`
- 新增或更新交付文档，例如：
  - `docs/delivery/API离线Linux部署说明.md`
  - `docs/delivery/README.md`
  - 根目录 `README.md` 中与离线部署相关的最小补充
- 为部署自测新增极少量辅助脚本

如确有必要，也允许极小范围修改现有服务代码，但前提必须同时满足：

- 修改只服务于离线部署脚本接入
- 不改变 `/v1/*` 业务语义
- 不改变现有测试预期
- 修改点必须在汇报中单独说明原因

## 5. 本轮禁止改动的范围

禁止：

- 改造现有 `/v1/*` 路由协议
- 修改错误码体系
- 修改鉴权策略
- 修改 URL 安全策略
- 趁机重构适配器
- 新增 Docker 作为唯一主路径
- 新增 systemd / RPM / DEB 安装体系
- 提交离线 tar.gz、wheelhouse、缓存、日志、大文件二进制产物

## 6. 实施时的关键约束

### 6.1 不能假设目标机预装 Python

部署包必须自带 Python 运行时；不能把“内网机器先手动安装 Python 3.11”当成默认前提。

### 6.2 不能只打 `ai-scanner/requirements.txt`

实际运行时还依赖上游 submodule 的依赖声明。必须按完整运行栈做依赖收集。

### 6.3 不能把 Windows 虚拟环境当成 Linux 产物

如需实际构建验证，必须在 Linux 环境或等价 Linux 容器环境执行。

### 6.4 不要把 build 产物纳入 git

必要时补 `.gitignore`，但不要把产物一并提交。

### 6.5 默认自测只要求 Prompt + Skills

MCP 不作为离线包默认自测必过项，因为：

- 它依赖 remote URL
- 当前安全策略会阻止私网、保留地址和 localhost

## 7. 你需要产出的内容

至少应产出：

- `deploy/linux_offline/build_bundle.sh`
- `deploy/linux_offline/all_in_one.sh`
- `deploy/linux_offline/templates/service.env.example`
- `deploy/linux_offline/warmup_runtime_assets.py`
- `deploy/linux_offline/self_test.py`
- `deploy/linux_offline/README.md`
- 至少一份交付文档说明离线部署怎么构建和怎么启动

## 8. 代码与脚本质量要求

- shell 脚本必须使用 `bash`
- shell 脚本至少通过 `bash -n`
- 路径处理必须尽量基于脚本自身目录，不能写死个人机器绝对路径
- 所有脚本应兼容“用户把 tar.gz 解压到任意目录”这一前提
- 日志、pid、data、cache 目录要落在 bundle 内部
- 配置模板不能包含真实密钥

## 9. 测试与验证要求

至少完成以下验证：

### 9.1 构建侧验证

- 构建脚本可执行
- 能生成离线包目录或 tar.gz
- manifest 正常生成

### 9.2 部署侧验证

- `./all_in_one.sh` 无参可完成安装并启动
- `./all_in_one.sh status` 能看见服务状态
- `GET /openapi.json` 返回 `200`

### 9.3 自测验证

- prompt 最小扫描通过，固定 `engines=["llm_guard"]`
- skills 最小扫描通过，固定 `engines=["skill_scanner"]`

## 10. 向 Codex 汇报时必须包含

你的汇报至少要有：

- 改动文件列表
- 每个核心脚本的职责
- 构建命令
- 自测命令
- 关键输出结果
- 是否实际做过 Linux 构建验证
- 是否实际做过离线安装验证
- 仍然存在的风险

## 11. Codex 复审重点

Codex 后续复审时，重点看以下事项：

### 11.1 方案是否跑偏

- 是否仍坚持“裸机离线一键部署”主路径
- 是否偷偷扩张为 Docker / systemd / 平台化工程

### 11.2 依赖是否真打全

- 是否覆盖 `llm-guard`、`skill-scanner`、`mcp-scanner`、`nova-proximity`
- 是否考虑模型/缓存预热
- 是否仅靠 `ai-scanner/requirements.txt`

### 11.3 一键体验是否成立

- 无参是否可启动
- 是否还需要手工执行多步命令
- 是否把路径写死

### 11.4 仓库是否被产物污染

- 是否误提交 wheelhouse
- 是否误提交 tar.gz
- 是否误提交 cache / logs / runtime

### 11.5 自测口径是否准确

- 是否把 MCP 误写成离线包必过项
- 是否对 `nova` 离线能力做了过度承诺

## 12. 最终要求

如果 Codex 还没复审通过，本轮不要自行宣布“交付完成”。

先按计划实现、跑验证、汇报证据，再等待复审意见。
