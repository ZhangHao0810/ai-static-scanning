# API 响应中文化 / LLM 翻译 Codex 实施计划

本文档由 Codex 编写，作为“统一静态扫描 API 服务响应中文化”的正式实施计划。Claude 后续只按本文档实施代码与测试，不自行扩张为国际化平台、双语响应体系或新一轮 API 契约设计。

## 0. 前置条件

- `Phase 1` 已完成，`/v1/scans/prompt`、`/v1/scans/skills`、`/v1/scans/mcp` 已可稳定返回统一响应
- 当前英文内容主要来自上游引擎和适配层，不是 v1 路由主动生成
- 已有专项设计文档：
  - [api-response-中文化-LLM翻译-Codex-设计方案.md](/home/zhanghao/zf_workspace/zfai-static-scanning/docs/plan/api-response-中文化-LLM翻译-Codex-设计方案.md)
- 当前协作分工已明确：
  - Claude 负责实现与代码提交
  - Codex 负责审查、阶段测试、验收把关

## 1. 本轮交付目标

本轮目标不是“把 API 做成多语言平台”，而是在不改变现有响应契约的前提下，把部分英文 finding 文案原位翻译成中文。

本轮必须同时满足：

- API 响应结构不变
- 不新增响应字段
- 不新增公开请求参数
- 只翻译指定已有字段的值
- 不破坏规则定位、证据追踪和程序侧兼容性

本轮期望产出：

- 为三类 `/v1/*` 扫描响应增加统一的内部翻译处理层
- 优先支持 `title`、`description`、`remediation` 的中文化
- 对 `metadata` 中少量确定为自然语言说明的字段建立白名单翻译能力
- 建立完整测试，证明“结构不变，仅值变化”

## 2. 本次范围与非范围

### 2.1 本次要做

- 新增统一的响应翻译内部模块
- 在三条 `/v1/*` 路由返回前接入同一套翻译逻辑
- 对白名单字段做原位翻译
- 对不可翻译值建立保护规则
- 对翻译失败做非阻断降级
- 新增单元测试、路由测试、样本回归测试
- 更新交付文档与测试说明

### 2.2 本次不做

- 不扩展 `models_v1.py` 的对外响应结构
- 不新增 `i18n`、`display_zh`、`translated_*` 等字段
- 不新增 `response_locale`、`translate_response` 等公开请求参数
- 不翻译 `raw_results`
- 不翻译 `summary`
- 不翻译 `evidence.snippet`
- 不翻译 `evidence.matched_rule`
- 不翻译 `category`
- 不递归翻译整个 `metadata`
- 不做前端适配或多语言能力平台化

## 3. 关键设计决策

### 3.1 中文化属于响应层内部能力

翻译逻辑统一放在响应返回前，而不是散落在各个 adapter 中。

原因：

- 英文来源分散，但统一输出入口集中
- adapter 应保留上游原始语义
- 结构稳定性更容易集中控制

### 3.2 第一阶段不改任何公开契约

第一阶段不新增：

- 请求参数
- 响应字段
- 数据模型属性

如需灰度，只允许使用服务端内部配置，不暴露到 API 契约。

### 3.3 只做“白名单字段原位翻译”

本轮不允许做响应体递归翻译。

本轮必须先回答两个问题：

1. 这个字段路径是否在白名单内
2. 这个值本身是否是可翻译的自然语言

两个条件同时满足，才允许翻译并回写原字段。

### 3.4 标识符与自然语言必须严格分离

以下值必须视为高风险，不得翻译：

- `category`
- `rule_id`
- `evidence.matched_rule`
- `evidence.snippet`
- 路径
- URL
- 命令
- 代码
- 枚举
- 稳定分类键

## 4. 推荐改动文件

### 4.1 建议新增

- `ai-scanner/translation/__init__.py`
- `ai-scanner/translation/field_selector.py`
- `ai-scanner/translation/value_guard.py`
- `ai-scanner/translation/llm_translator.py`
- `ai-scanner/translation/response_translator.py`

### 4.2 必改

- `ai-scanner/routers/v1_prompt.py`
- `ai-scanner/routers/v1_skills.py`
- `ai-scanner/routers/v1_mcp.py`

### 4.3 可能需要改动

- 与 `LLM_*` 读取相关的配置模块
- 与依赖注入或服务初始化相关的模块

前提：

- 仅在不改变对外 API 契约的情况下接入

### 4.4 测试建议新增 / 修改

- `ai-scanner/tests/test_router_v1_prompt.py`
- `ai-scanner/tests/test_router_v1_skills.py`
- `ai-scanner/tests/test_router_v1_mcp.py`
- `ai-scanner/tests/test_translation_field_selector.py`
- `ai-scanner/tests/test_translation_value_guard.py`
- `ai-scanner/tests/test_translation_response_translator.py`

## 5. 详细实施方案

### 5.1 字段白名单选择器

在 `translation/field_selector.py` 中实现“字段路径级”的可翻译选择能力。

第一阶段建议白名单：

- `findings[].title`
- `findings[].description`
- `findings[].remediation`

第二优先级候选项，只有在代码和样本确认语义稳定后才可加入：

- `findings[].metadata.threat_type`
- `findings[].metadata.classification`
- `findings[].metadata.description`
- `findings[].metadata.reason`
- `findings[].metadata.summary`

要求：

- 白名单基于真实字段路径，不凭空创造字段
- 白名单收敛在少量高价值字段
- 后续新增路径必须补测试

### 5.2 值保护器

在 `translation/value_guard.py` 中实现“值级”的跳过判断。

必须跳过的典型值：

- 空值
- 纯数字
- 规则编号
- 明显枚举
- 路径
- URL
- Shell 命令
- 代码块
- JSON / YAML / XML 文本
- snippet 风格的多行内容

要求：

- 即使字段路径命中白名单，只要值看起来像标识符或代码，也要跳过
- 保护规则需要可测试、可扩展

### 5.3 LLM 翻译器

在 `translation/llm_translator.py` 中实现统一翻译入口。

要求：

- 复用当前项目既有 `LLM_*` 配置
- 批量翻译同一响应中的多段文本
- 对重复文本做去重
- 提示词严格要求“忠实翻译，不改技术标识”
- 翻译失败时返回失败项，不抛出会中断主请求的异常

输出建议：

- 以内部映射形式返回 `item_id -> translated_text`
- 只服务于内部字段回写，不引入新模型字段

### 5.4 响应翻译器

在 `translation/response_translator.py` 中实现统一主流程：

1. 接收 `ScanResult`
2. 收集所有候选字段引用
3. 基于 `value_guard` 过滤不可翻译值
4. 去重并批量调用 LLM
5. 将翻译结果原位写回同一字段
6. 返回结构不变的 `ScanResult`

要求：

- 不修改 `summary`
- 不修改 `raw_results`
- 不修改 `engine_results`
- 不新增 warning 字段格式
- 翻译失败时保留原值

### 5.5 路由接入

在三条 `/v1/*` 路由中统一接入 `response_translator`。

推荐接入点：

- `ScanSummary.compute()` 完成之后
- 响应模型返回之前

要求：

- 三条路由行为一致
- 翻译层是可关闭的内部能力
- 未启用时响应完全保持当前行为

### 5.6 服务端内部开关

由于本轮不允许新增公开请求参数，如需灰度或开关，建议只使用服务端内部配置，例如：

- `RESPONSE_TRANSLATION_ENABLED`
- `RESPONSE_TRANSLATION_TARGET_LANG`

说明：

- 这类配置属于服务部署内部能力
- 不构成 API 契约变更
- 具体命名可由 Claude 结合现有配置体系落地

## 6. 分阶段任务拆分

本轮建议拆成四个工作包，由 Claude 顺序实施，Codex 在关键节点做复审与阶段测试。

### WP1：字段路径盘点与翻译白名单

Claude 负责：

- 盘点三条 `/v1/*` 路由返回中的真实字段路径
- 落地第一版白名单选择器
- 明确第一阶段纳入翻译的 metadata 子字段

交付标准：

- `title`、`description`、`remediation` 已进入白名单
- 是否纳入 `metadata.threat_type`、`metadata.classification` 有明确代码证据和样本依据
- 没有凭空新增字段假设

Codex 审查重点：

- 白名单是否严格收敛
- 是否误把结构设计成可扩展响应模型
- 是否错误把 `category`、`matched_rule`、`snippet` 纳入翻译

### WP2：值保护与 LLM 翻译基础能力

Claude 负责：

- 实现 `value_guard`
- 实现 `llm_translator`
- 补去重、批量翻译和失败回退逻辑

交付标准：

- 可翻译值能正常获得中文结果
- 明显 ID / URL / 代码 / snippet 能被跳过
- 单条翻译失败不会中断整次请求

Codex 审查重点：

- 翻译提示词是否足够克制
- 是否存在误翻技术标识的风险
- 是否复用了既有 `LLM_*` 配置

### WP3：三条路由接入与行为一致性

Claude 负责：

- 在 prompt / skills / mcp 三条路径接入统一翻译器
- 增加内部开关
- 保证未启用时行为不变

交付标准：

- 三条路径接入方式一致
- 启用后只看到字段值变化，不看到结构变化
- 关闭时与当前响应保持一致

Codex 审查重点：

- 是否真的没有改响应契约
- 是否污染了 `raw_results`
- 是否影响 `summary` 和 `engine_results`

### WP4：测试、文档与回归

Claude 负责：

- 补单元测试、路由契约测试、样本回归测试
- 更新交付文档
- 提供中英前后对比样例

交付标准：

- 测试覆盖“关闭翻译 / 开启翻译”两条路径
- 有明确断言证明结构不变
- 文档能说明白名单和跳过规则

Codex 审查重点：

- 是否覆盖了误翻保护测试
- 是否覆盖了翻译失败降级路径
- 是否覆盖了三条 `/v1/*` 路由

## 7. Claude 具体开发任务清单

Claude 本轮建议按以下顺序实施：

1. 盘点真实字段路径和样本
2. 实现 `field_selector.py`
3. 实现 `value_guard.py`
4. 为选择器和保护器补单元测试
5. 实现 `llm_translator.py`
6. 实现 `response_translator.py`
7. 在三条 `/v1/*` 路由接入
8. 补路由与集成测试
9. 更新交付文档
10. 跑回归并提交代码

Claude 本轮不负责：

- 改 `models_v1.py` 对外字段
- 设计公开语言切换协议
- 做前端消费层改造
- 做多语言平台化抽象

## 8. Codex 审查与阶段测试职责

本轮按用户指定分工：

- Claude 负责开发与代码提交
- Codex 负责审查与阶段测试

### 8.1 设计与实现审查

Codex 需要重点审查：

- 是否严格满足“只改值、不改结构”
- 是否只翻译白名单字段
- 是否正确跳过 `snippet`、`matched_rule`、路径、URL、代码
- 是否没有引入新的公开参数和公开字段

### 8.2 阶段测试

每个工作包完成后，Codex 至少做一轮阶段测试：

1. WP1 完成后

- 验证白名单字段路径与真实模型一致
- 验证未误纳入高风险字段

2. WP2 完成后

- 验证保护规则能拦住 ID、URL、代码、snippet
- 验证 LLM 翻译失败不会中断主流程

3. WP3 完成后

- 验证三条路由返回结构完全不变
- 验证只允许字段值变化
- 验证 `raw_results`、`summary`、`engine_results` 未被改写

4. WP4 完成后

- 跑指定测试集
- 做接口级抽样验证
- 输出复审结论

### 8.3 复审输出格式

若 Claude 交付存在问题，Codex 输出应以 findings 为主，至少包括：

- 问题描述
- 风险等级
- 影响范围
- 缺失测试
- 修复建议

## 9. 测试计划

### 9.1 单元测试

建议至少覆盖：

- 字段路径白名单命中与未命中
- `metadata` 白名单路径判断
- 值保护器对 URL / 路径 / 代码 / 枚举 / 规则 ID 的跳过
- LLM 翻译器的去重逻辑
- LLM 翻译失败时的回退逻辑
- 原位回写逻辑只修改目标字段

### 9.2 路由契约测试

三条路由都要覆盖：

- 翻译关闭时响应与当前一致
- 翻译开启时结构完全不变
- `title` / `description` / `remediation` 可变成中文
- `category` / `matched_rule` / `snippet` 保持原样
- `raw_results` 保持原样

### 9.3 样本回归建议

建议优先使用现有样本：

- `testdata/prompts/*`
- `testdata/skills/*`
- `testdata/mcp/*`

至少验证：

- Prompt 注入样本
- 恶意 skill 样本
- MCP demo 样本

### 9.4 必跑回归

Claude 交付前建议至少运行：

- `pytest ai-scanner/tests/test_router_v1_prompt.py`
- `pytest ai-scanner/tests/test_router_v1_skills.py`
- `pytest ai-scanner/tests/test_router_v1_mcp.py`
- `pytest ai-scanner/tests/test_translation_field_selector.py`
- `pytest ai-scanner/tests/test_translation_value_guard.py`
- `pytest ai-scanner/tests/test_translation_response_translator.py`

交付收口前建议仍跑：

- `cd ai-scanner && .venv311/bin/python -m pytest tests`

## 10. 验收口径

本轮验收通过，至少应满足：

1. 结构不变

- 响应字段名、层级、类型、数组结构全部不变

2. 值变更受控

- 只有白名单字段值可能被翻译为中文

3. 标识符不丢

- `category`
- `matched_rule`
- `snippet`
- 路径
- URL
- 代码片段

以上内容必须保持原样

4. 失败可降级

- 翻译失败不会导致扫描任务整体失败
- 失败字段保留原值

5. 原始结果不被污染

- `raw_results` 仍保留原始内容

6. 文档完整

- 白名单范围
- 跳过规则
- 开关方式
- 测试说明

以上内容都需要补齐

## 11. 风险点与防失控约束

### 11.1 最大风险：结构悄悄漂移

哪怕只是顺手新增一个翻译字段，也会违反本轮约束。

Claude 禁止：

- 修改对外响应模型
- 新增翻译衍生字段
- 通过 `metadata` 偷塞翻译结果

### 11.2 第二风险：误翻证据与规则标识

Claude 禁止：

- 翻译 `matched_rule`
- 翻译 `snippet`
- 翻译规则 ID
- 翻译路径、URL、代码

### 11.3 第三风险：metadata 范围失控

Claude 不要对 `metadata` 做递归翻译。

只能：

- 先证明确有稳定自然语言字段
- 再把具体字段路径纳入白名单

## 12. Claude 交付要求

Claude 完成实现后，建议按以下格式回传给 Codex：

1. 本轮实际修改文件
2. 白名单字段路径清单
3. 值保护规则摘要
4. 新增测试列表
5. 实际跑过的测试命令与结果
6. 一条翻译前后的响应对比样例
7. 已知未覆盖点或风险

## 13. 下一步建议

Claude 下一步直接按本文档实施。

Codex 在 Claude 完成首轮实现后，按以下顺序推进：

1. 代码复审
2. 阶段测试
3. 输出 findings 与修复建议
4. Claude 修复并再次提交
5. Codex 最终收口

本计划以“只改值、不改结构”为唯一主线，不再接受任何 `i18n`、新增展示字段或公开请求参数的扩展实现。
