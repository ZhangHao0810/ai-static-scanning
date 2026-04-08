# API Delivery / 离线 Linux 交付包瘦身第一周期 Codex 实施计划

本文档用于固化“离线 Linux 一键部署包瘦身”的第一周期边界、清单与实施路径。

本轮只处理：

- 默认避免把整套 CUDA wheel 带进离线交付包
- 为构建链增加 fail-fast 护栏，阻止 GPU 依赖重新混入

本轮不处理：

- `skill-scanner` / `mcp-scanner` 的 LLM provider 依赖拆分
- `llm-guard` 的 Presidio / spaCy 依赖重构
- API 契约、引擎选择逻辑、运行时功能扩展

## 1. 背景

结合当前交付日志、[docs/review/离线交付包-全局资产审计与瘦身建议-2026-04-03.md](/home/zhanghao/zf_workspace/zfai-static-scanning/docs/review/离线交付包-全局资产审计与瘦身建议-2026-04-03.md) 和现有构建脚本，可确认当前离线包偏大的主因已从“源码误打包”转向“运行时依赖过宽”。

当前最显著的体积热点是：

- `torch`
- `torch` 在 Linux 上解析出的 `nvidia-*` / `cuda-*` / `triton` 依赖

这部分体积大、安装日志噪音大，而且对当前默认交付目标并非必然需要。

## 2. 瘦身清单

### 2.1 P0：第一周期必须处理

- `torch` 默认切换为 CPU-only wheel 获取策略
- 禁止 `requirements.lock` 混入：
  - `nvidia-*`
  - `cuda-*`
  - `triton`
- 禁止 `runtime/wheelhouse/` 混入对应 wheel / sdist

### 2.2 P1：后续建议处理

- 将 `skill-scanner` 的多厂商 LLM SDK 从基础依赖拆为可选 extras：
  - `anthropic`
  - `openai`
  - `google-genai`
  - `google-generativeai`
  - `litellm`
- 评估 `mcp-scanner` 的 `litellm` 是否可改为可选依赖

### 2.3 P2：后续审慎评估

- `llm-guard` 的 Presidio / spaCy 依赖链是否可继续分层
- `onnxruntime`、`sentence-transformers` 等间接重依赖是否还能进一步压缩

## 3. 第一周期范围

本轮仅允许改动以下内容：

- `deploy/linux_offline/build_bundle.sh`
- `deploy/linux_offline/README.md`
- 与离线构建约束直接相关的新文件
- 本文档及少量交付说明文档

本轮不允许：

- 修改 `/v1/*` API 行为
- 修改默认启用的扫描器集合
- 修改 warmup 的功能覆盖面
- 顺手引入第二周期依赖拆分

## 4. 实施方案

### 4.1 目标

将离线构建默认 profile 固定为：

`CPU-only torch`

并保留一个可显式覆盖的逃生口，避免彻底锁死未来的 GPU 构建可能性。

### 4.2 具体做法

1. 在 `deploy/linux_offline/` 下增加 torch CPU 约束模板文件
2. 在 `build_bundle.sh` 中新增默认变量：
   - `BUILD_TORCH_PROFILE=cpu`
   - `BUILD_TORCH_VERSION=<当前兼容版本>`
   - `BUILD_TORCH_CPU_INDEX_URL=https://download.pytorch.org/whl/cpu`
3. 构建阶段渲染约束文件，并把它同时传给：
   - `pip install`
   - `pip download`
4. 在生成 `requirements.lock` 后做一次检查，若发现 GPU 相关依赖则直接失败
5. 在下载完成后再检查一次 `wheelhouse/`，若存在 GPU 相关产物则直接失败

### 4.3 为什么先在构建层做

第一周期优先在离线构建层收口，而不立即修改上游包声明，原因是：

- 改动范围更小
- 对现有 API 行为影响更低
- 便于快速验证“默认交付包是否变轻”
- 失败时可快速回退

## 5. 验收口径

第一周期完成后，应满足以下验收条件：

- `build_bundle.sh` 默认使用 CPU-only torch 约束
- 默认构建链不再把 `nvidia-*` / `cuda-*` / `triton` 写入 `requirements.lock`
- 默认 `wheelhouse/` 中不再出现对应 wheel / sdist
- `warmup_runtime_assets.py` 仍可按原默认 profile 执行
- `all_in_one.sh self-test` 的目标能力不变：
  - `/openapi.json`
  - `POST /v1/scans/prompt` with `llm_guard`
  - `POST /v1/scans/skills` with `skill_scanner`

## 6. 风险与回退

### 6.1 主要风险

- 选定的 CPU-only torch 版本与当前依赖解析不兼容
- PyTorch CPU wheel 索引地址或 wheel tag 与构建环境不匹配
- 某些间接依赖仍可能从默认索引拉入 GPU 相关包

### 6.2 回退策略

如第一周期在兼容性上受阻，仅允许回退以下单点：

- 通过环境变量切回非 CPU profile

不允许因为第一周期受阻而顺手引入新的依赖拆分或 API 变更。

## 7. 本轮完成定义

本轮可视为完成，当且仅当：

- 文档已明确瘦身清单与周期边界
- 构建脚本已默认启用 CPU-only torch
- 构建脚本已具备 GPU 依赖 fail-fast 护栏
- 已完成脚本级静态验证

Linux 外网构建与真实包体对比可作为本轮后的补充验证证据，但不属于本次提交内必须一并完成的扩展工作。
