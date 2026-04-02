# API Delivery / 离线 Linux 一键部署包 Codex 复审意见

本文档基于当前工作区中的实现文件复审得出，重点关注“是否真的可在 Linux 裸机离线一键部署”，而不是样式或措辞。

## 复审结论

当前实现**未达到可交付状态**，存在至少 4 个会影响构建、安装或自测通过的实质性问题。其中第 1 项为阻塞问题，需优先修复。

## Findings

### 1. 阻塞：`build_bundle.sh` 在生成 `requirements.lock` 时包含一段会直接失败的重复内联 Python，构建脚本无法稳定走完

文件：`deploy/linux_offline/build_bundle.sh`

位置：约第 160-225 行

问题说明：

- 脚本先执行了一次：
  - `python3 - <<'PYEOF'`
- 但这段 Python 代码内部直接读取 `sys.argv[1]`、`sys.argv[2]`、`sys.argv[3]`
- 这次调用并没有向 Python 传参，因此在 `set -euo pipefail` 下会直接抛出 `IndexError` 并中断构建
- 后面又紧接着执行了一次几乎相同的 `${INSTALL_VENV}/bin/python - ... <<'PYEOF'`，明显是重复残留逻辑

影响：

- 外网构建阶段无法稳定产出 `requirements.lock`
- 后续 wheelhouse 生成、bundle 装配、tar.gz 打包都会被阻断

修复建议：

- 删除前一段无参数的 `python3 - <<'PYEOF' ... PYEOF`
- 只保留一段真正带参数执行的 Python 逻辑
- 修复后必须在 Linux 环境实际跑通 `bash deploy/linux_offline/build_bundle.sh`

### 2. 高：`self_test.py` 的 Prompt 自测请求字段写错了，调用实际 API 会返回校验失败

文件：`deploy/linux_offline/self_test.py`

位置：约第 172-179 行

对照：`ai-scanner/models_v1.py` 第 231-242 行、`ai-scanner/routers/v1_prompt.py` 第 332-344 行

问题说明：

- 自测脚本发送的是：
  - `{"prompt": "...", "engines": ["llm_guard"]}`
- 但实际 `/v1/scans/prompt` 请求模型要求字段是：
  - `text: str`
- 路由层也明确读取 `request.text`

影响：

- `./all_in_one.sh self-test` 中的 Prompt 自测会直接失败
- 会给交付方造成“服务不可用”的误判

修复建议：

- 把自测请求体中的 `prompt` 改为 `text`
- 最好增加对返回 4xx 的错误打印，让现场更容易定位是契约问题而非服务启动问题

### 3. 高：`self_test.py` 生成的 Skills 样本不符合当前服务要求，默认自测会被技能根目录解析拒绝

文件：`deploy/linux_offline/self_test.py`

位置：约第 216-232 行

对照：`ai-scanner/routers/v1_skills.py` 第 210-227 行

问题说明：

- 自测 ZIP 中写入的是小写文件名：
  - `skill.md`
- 当前服务判定 skill 根目录时严格查找的是大写：
  - `SKILL.md`
- 若 ZIP 中不存在 `SKILL.md`，服务会返回：
  - `MISSING_REQUIRED_FIELD`

影响：

- `./all_in_one.sh self-test` 中的 Skills 自测会稳定失败
- 会误导交付方以为 `skill_scanner` 离线不可用

修复建议：

- 把自测 ZIP 中的文件名改为 `SKILL.md`
- 建议样本结构直接做成最小合法 skill 包，避免 README-only 或大小写歧义

### 4. 高：`all_in_one.sh` 的离线安装流程会静默吞掉依赖安装失败，可能在缺依赖时仍错误写入“安装成功”标记

文件：`deploy/linux_offline/all_in_one.sh`

位置：约第 87-109 行、142 行

问题说明：

- 脚本先只强制安装 4 个核心包：
  - `fastapi uvicorn python-multipart aiosqlite`
- 然后尝试从 wheel 文件名推导包名批量安装，但该逻辑本身并不可靠
- 接着又逐个安装 wheel 文件，但这里对每个失败都使用了：
  - `|| true`
- 最后不管中间是否缺包，都直接写入 `.installed`

额外风险：

- `build_bundle.sh` 第二段 `pip download` 明确允许补充下载非 wheel 产物；如果 wheelhouse 中含有 `.tar.gz`/sdist，本安装逻辑并不会稳定覆盖这些依赖
- 对 `llm-guard / torch / presidio / transformers / yara*` 这类复杂依赖来说，静默忽略失败非常危险

影响：

- 目标机可能显示“安装成功”，但真正启动时才因为缺包失败
- 现场排障成本会被显著放大

修复建议：

- 不要吞掉安装失败
- 使用一份明确的离线安装清单进行安装，例如基于构建阶段生成的 `requirements.lock`
- 如果 wheelhouse 中包含 sdist，则部署侧也必须显式支持从本地 sdist 安装，或者构建侧就保证只产出可安装的 wheel
- 只有在完整安装成功后，才能写 `.installed`

## 建议修复顺序

1. 先修 `build_bundle.sh` 的阻塞问题，确保构建链条可跑完
2. 再修 `self_test.py` 的 Prompt 与 Skills 契约错误
3. 再收紧 `all_in_one.sh` 的安装失败处理逻辑
4. 最后在 Linux 环境实际完成：
   - 外网构建验证
   - 内网离线安装验证
   - `./all_in_one.sh self-test` 验证

## 额外说明

当前我只能在 Windows 工作区做静态复审，尚未看到 Claude 提供的 Linux 实机验证证据。因此即使上述问题修完，也仍需以 Linux 构建与离线部署实测结果作为最终验收依据。
