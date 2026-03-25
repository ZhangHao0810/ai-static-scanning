# 统一静态扫描 API 服务：能力边界与建设建议

## 1. 文档目的

本文档用于沉淀当前项目在主线方向上的阶段性结论，供后续开发实施参考。

这里的主线不再以 `docs/design` 下的临时原型和平台概念稿为核心约束，而是回到当前项目真正要完成的目标：

- 深刻掌握 `nova-proximity`、`skill-scanner`、`mcp-scanner`、`llm-guard` 四个扫描引擎的能力边界
- 设计并落地一套健全、完备、可用的统一 API 服务
- 面向第三方系统提供 AI 安全静态扫描能力

因此，本文档的定位是：

- 作为后续开发的需求澄清材料
- 作为 API 服务架构设计的输入
- 作为测试规划和验收设计的依据

## 2. 当前主线的重新定义

### 2.1 正确的问题定义

当前项目的核心目标不是优先构建一个“大而全的平台界面”，也不是优先对齐临时设计稿中的租户、看板和管理端页面，而是：

`构建一个以四个安全扫描引擎为底座的统一静态扫描 API 编排服务。`

这个 API 编排服务需要解决的核心问题是：

- 不同扫描引擎的输入形式不同
- 不同扫描引擎的输出模型不同
- 不同扫描引擎的依赖条件不同
- 不同扫描引擎的适用场景和可靠性边界不同
- 第三方系统接入时需要统一、稳定、可版本化的 API 协议

### 2.2 统一服务的真正价值

`ai-scanner` 的价值不在于替代上游扫描器，而在于：

- 统一入口
- 统一任务模型
- 统一结果模型
- 统一鉴权、限流、审计
- 统一文件与远程目标治理
- 统一第三方调用体验

因此，`ai-scanner` 应该被视为：

`统一编排层 + 结果归一化层 + 服务治理层`

而不是：

- 自己重写全部规则引擎
- 直接复制上游工具全部能力并重新发明一套平台
- 在能力边界还不清楚时过早做重管理后台

## 3. 四大引擎能力边界

本节结论主要基于以下材料：

- `nova-proximity/README.md`
- `nova-proximity/lib/nova_evaluator_lib.py`
- `nova-proximity/lib/skill_scanner_lib.py`
- `nova-proximity/lib/mcp_scanner_lib.py`
- `skill-scanner/README.md`
- `skill-scanner/docs/user-guide/api-server.md`
- `mcp-scanner/README.md`
- `mcp-scanner/mcpscanner/server.py`
- `llm-guard/README.md`

### 3.1 LLM Guard

#### 定位

适合定位为：

`Prompt 专项扫描引擎`

#### 适合承担的职责

- Prompt 文本安全体检
- 输入内容同步扫描
- 低延迟场景下的基础风险识别
- 作为统一服务中的默认 Prompt 基线引擎

#### 主要能力

- PromptInjection
- Toxicity
- Gibberish
- InvisibleText
- Secrets
- Sentiment
- BanTopics
- Anonymize
- Regex
- TokenLimit
- Language
- Code 等输入扫描器

#### 优势

- 本地可跑，外部依赖较少
- 对单条文本扫描友好
- 适合做同步 API
- 适合做“快速体检层”

#### 边界

- 不适合承担 Skills 包或 MCP 服务的结构化安全分析
- 更偏向分类与规则判定，不是完整审计引擎
- 结果粒度偏单扫描器视角，天然不等于完整风险报告

#### 结论

- 应作为 `Prompt API` 的默认引擎之一
- 不应被设计为统一服务里的“全能扫描器”

### 3.2 Nova Proximity

#### 定位

适合定位为：

`跨 Prompt / Skills / MCP 的广谱扫描引擎`

#### 适合承担的职责

- 跨对象统一补盲
- 规则驱动的广谱风险扫描
- 对 Prompt / Skills / MCP 进行统一风格的二次审查
- 提供规则匹配和 remediation 风格输出

#### 主要能力

- Prompt 规则评估
- Skills 扫描
- MCP 扫描
- NOVA 规则
- LLM evaluator
- JSON / Markdown 报告

#### 优势

- 覆盖范围广
- 对三类对象都有能力
- 规则扩展性较好
- 适合做统一编排中的“通用引擎”

#### 边界

- 不是每个领域最深的专家工具
- 结果模型异构，统一归一化成本高
- 对 LLM evaluator 和规则文件较敏感
- 存在 GPL 许可风险，需要持续治理

#### 结论

- 适合作为统一平台中的广谱引擎和补盲引擎
- 不建议把统一 API 的契约模型完全建立在 Nova 的原始结果之上

### 3.3 Skill Scanner

#### 定位

适合定位为：

`Skills 专家扫描引擎`

#### 适合承担的职责

- Agent Skills 包深度静态扫描
- 行为分析和语义分析
- 策略化扫描
- 报告输出和 CI/CD 集成

#### 主要能力

- Static analyzer
- Bytecode analyzer
- Pipeline analyzer
- Behavioral analyzer
- LLM analyzer
- Meta analyzer
- VirusTotal analyzer
- AI Defense analyzer
- Policy
- HTML / SARIF / JSON / Markdown 输出
- API server

#### 优势

- 对 Skills 的覆盖最完整
- 多分析器组合能力强
- 文档成熟
- 已明确 best-effort 语义，产品边界表达清楚
- 可直接为第三方集成提供报告形式和失败阈值能力

#### 边界

- 聚焦 Skills，不适合泛化成三类对象的统一引擎
- 配置面较宽，API 设计必须节制，否则会导致接口复杂度失控
- 更适合异步任务，而不是默认同步调用

#### 结论

- 应作为 `Skills API` 的主引擎
- 当前 `ai-scanner` 对它的能力暴露远远不够

### 3.4 MCP Scanner

#### 定位

适合定位为：

`MCP 专家扫描引擎`

#### 适合承担的职责

- 远程 MCP 服务扫描
- stdio MCP 服务扫描
- MCP 工具、提示、资源、初始化指令扫描
- readiness 检查
- 行为分析
- 静态离线 JSON 扫描

#### 主要能力

- remote
- stdio
- config
- known-configs
- prompts
- resources
- instructions
- supplychain / behavioral
- static
- YARA / LLM / Cisco AI Defense analyzer
- REST API server

#### 优势

- MCP 场景覆盖最完整
- 场景拆分细致，天然适合设计成多模式 API
- 有现成 REST API 服务思路可借鉴
- 适合第三方系统调用和流水线集成

#### 边界

- 不是通用 Prompt 扫描器
- 不是 Skills 扫描器
- 认证、网络、协议兼容、超时、SSRF 等安全治理复杂度高
- 对 Python 版本和运行环境要求更高

#### 结论

- 应作为 `MCP API` 的主引擎
- 当前 `ai-scanner` 仅使用了它很小的一部分能力

## 4. 对统一服务的架构结论

### 4.1 统一服务不应做什么

统一服务不应优先投入在以下方向：

- 重管理后台先行
- 先做租户、看板、产品树等平台形态
- 自己重新实现一套完整规则引擎
- 过早承诺全场景扫描、全对象低时延、全格式全报告

### 4.2 统一服务应该优先做什么

统一服务应该优先完成以下几件事：

- 统一能力建模
- 统一请求/响应契约
- 统一任务调度
- 统一结果归一化
- 统一原始结果透传
- 统一服务治理

### 4.3 推荐的产品定位

建议将 `ai-scanner` 定位为：

`一套面向第三方系统开放的 AI 安全静态扫描 API 服务`

面向对象包括：

- Prompt 文本
- Skills 包或目录
- MCP 服务、MCP 源码、MCP 配置、MCP 静态 JSON

服务目标包括：

- 可调用
- 可追踪
- 可扩展
- 可版本化
- 可审计
- 可测试

## 5. 当前 ai-scanner 的现状评估

本节聚焦当前代码实现，而不是临时平台设计。

核心文件包括：

- `ai-scanner/main.py`
- `ai-scanner/models.py`
- `ai-scanner/task_store.py`
- `ai-scanner/routers/prompt.py`
- `ai-scanner/routers/skills.py`
- `ai-scanner/routers/mcp.py`
- `ai-scanner/adapters/*.py`

### 5.1 已具备的优点

- 已经具备统一入口骨架
- 已经具备适配器模式
- 已经支持 Prompt / Skills / MCP 三类路由
- 已经具备异步任务的最小骨架
- 已经可以在本地拉起并执行基本扫描

### 5.2 主要短板

#### 5.2.1 能力建模不足

虽然已经接入四个扫描器，但当前暴露的只是“最小调用路径”，还没有形成完整能力矩阵。

典型表现：

- `skill-scanner` 的 policy、meta、custom rules、format、batch 等能力未充分纳入
- `mcp-scanner` 的 stdio、static、readiness、instructions、known-configs、behavioral 等能力未纳入统一设计
- `nova` 的 rule file、evaluator、报告模式、递归扫描等未形成稳定 API 参数
- `llm-guard` 的策略配置能力仍较薄

#### 5.2.2 API 契约仍偏 demo

当前 API 更像“帮你跑一下工具”，还不是“面向第三方系统的产品级 API”。

缺少：

- 明确的 API 版本化
- 能力发现接口
- 统一错误码体系
- 原始结果与归一化结果并存模型
- 幂等机制
- webhook 回调
- 更清晰的同步/异步边界

#### 5.2.3 任务模型不具备产品级可靠性

当前任务存储为内存单例，意味着：

- 进程重启丢任务
- 无法做可靠审计
- 无法做重试治理
- 无法做长期查询和分页
- 不适合真实第三方接入

#### 5.2.4 服务治理不足

目前还缺少第三方 API 必需的治理能力：

- API Key 鉴权
- 限流
- 配额
- 调用审计
- 任务 TTL
- 文件上传安全治理
- URL 安全治理
- 可观测性

#### 5.2.5 安全治理存在明显风险点

当前实现中值得优先处理的点包括：

- ZIP 解压安全
- 扫描失败时的总体安全语义
- 远程 MCP URL 的校验与 SSRF 防护
- 适配器加载失败的静默吞错

## 6. 统一 API 设计建议

### 6.1 顶层资源建议

建议统一服务只保留三类主扫描资源：

- `POST /v1/scans/prompt`
- `POST /v1/scans/skills`
- `POST /v1/scans/mcp`

配套公共资源：

- `GET /v1/scans/{scan_id}`
- `GET /v1/scans/{scan_id}/result`
- `GET /v1/engines`
- `GET /v1/capabilities`

可选扩展资源：

- `POST /v1/scans/batch`
- `POST /v1/scans/{scan_id}/cancel`
- `POST /v1/webhooks/test`

### 6.2 同步与异步边界

建议如下：

- Prompt：默认同步，可选异步
- Skills：默认异步
- MCP：默认异步

原因：

- Prompt 单文本更适合低延迟交互
- Skills 和 MCP 场景天然更重，且输入形态更复杂
- 第三方系统更容易围绕异步任务构建流程

### 6.3 统一请求模型建议

请求模型建议包含四层：

#### 第一层：目标定义

- `target_type`
- `text`
- `file`
- `path`
- `server_url`
- `stdio_command`
- `config_path`
- `static_json`

#### 第二层：引擎选择

- `engines`
- `preferred_engine`
- `fallback_engines`

#### 第三层：引擎专属参数

- `engine_options.llm_guard`
- `engine_options.nova`
- `engine_options.skill_scanner`
- `engine_options.mcp_scanner`

#### 第四层：统一服务参数

- `async`
- `timeout_seconds`
- `priority`
- `webhook_url`
- `tags`
- `idempotency_key`
- `include_raw_results`

### 6.4 统一结果模型建议

统一结果模型不要只保留“归一化 finding”，建议至少有三层：

#### 第一层：统一摘要

- `scan_id`
- `scan_type`
- `status`
- `overall_safe`
- `overall_severity`
- `engine_summary`
- `finding_counts`

#### 第二层：归一化 findings

- `engine`
- `category`
- `severity`
- `title`
- `description`
- `location`
- `evidence`
- `remediation`
- `confidence`

#### 第三层：原始结果透传

- `raw_results.llm_guard`
- `raw_results.nova`
- `raw_results.skill_scanner`
- `raw_results.mcp_scanner`

这样可以兼顾：

- 第三方系统快速消费统一字段
- 后续排障和结果追溯
- 避免因统一层过度抹平而损失上游能力

### 6.5 能力透传原则

统一，不等于阉割。

建议设计原则为：

- 公共能力统一
- 专属能力透传

示例：

- `llm-guard`：`scanner_names`、阈值、语言类配置
- `nova`：`rule_file`、`evaluator`、`recursive`
- `skill-scanner`：`use_behavioral`、`use_llm`、`enable_meta`、`policy`、`custom_rules`
- `mcp-scanner`：`analyzers`、`scan_prompts`、`scan_resources`、`readiness`、`stdio_args`

## 7. 第三方 API 服务必须补齐的治理能力

### 7.1 鉴权

建议第一版至少支持：

- API Key

后续可扩展：

- JWT
- 租户级 Access Token

### 7.2 限流与配额

建议至少支持：

- 每 API Key 每分钟请求数
- 并发任务数上限
- 上传文件大小限制
- LLM analyzer 使用额度限制

### 7.3 文件上传安全

必须治理：

- ZIP 大小限制
- ZIP entry 数量限制
- 解压后总大小限制
- 路径穿越检测
- 临时目录生命周期管理

### 7.4 远程目标安全

必须治理：

- URL scheme 白名单
- 内网与保留地址限制
- SSRF 防护
- DNS 解析治理
- 请求超时和重试策略

### 7.5 可观测性

建议统一采集：

- scan_id
- request_id
- engine_name
- engine_duration
- queue_wait_duration
- upload_size
- result_size
- error_code

### 7.6 审计

对第三方服务而言，最少应记录：

- 谁发起了扫描
- 扫描了什么对象
- 调用了哪些引擎
- 使用了哪些高成本 analyzer
- 结果摘要
- 失败原因

## 8. 测试工程建议

当前阶段最重要的不是补 UI 自动化，而是先建立统一服务自己的测试闭环。

### 8.1 建议建立的测试层次

#### 8.1.1 契约测试

验证：

- 请求字段校验
- 响应字段完整性
- 错误码稳定性
- 版本兼容性

#### 8.1.2 引擎集成测试

验证：

- 四个适配器是否可用
- 最小调用路径是否稳定
- 参数透传是否生效
- 原始结果与归一化结果是否一致

#### 8.1.3 恶意样本回归测试

使用现有 `testdata` 与上游样本，验证：

- Prompt 注入检出
- Skills 外泄检出
- MCP 工具投毒检出
- 安全样本误报率

#### 8.1.4 失败语义测试

重点验证：

- 某个引擎抛错时，整体状态如何表达
- 某个 analyzer 缺依赖时，如何反馈
- 某个远程服务超时时，结果是否可追踪
- 异步任务中途失败后，状态是否稳定

#### 8.1.5 安全测试

重点验证：

- Zip Slip
- Zip Bomb
- SSRF
- 非法 URL scheme
- 超长文本
- 非 UTF-8 文本
- 多并发上传

#### 8.1.6 性能测试

至少覆盖：

- Prompt 同步扫描耗时
- Skills 异步队列吞吐
- MCP 扫描在不同 analyzer 组合下的耗时
- 并发任务数上限

### 8.2 建议的验收语义

不要把“无 findings”当成“绝对安全”。

对外建议统一表达为：

- `no_findings`
- `findings_detected`
- `scan_failed`
- `partial_success`

比简单 `safe / unsafe` 更稳妥。

## 9. 建议的实施优先级

### Phase A：能力矩阵与 API 契约

先做清楚：

- 四大引擎能力矩阵
- 统一 API 版本设计
- 统一结果模型
- 同步/异步边界

### Phase B：服务治理基础

优先补：

- 任务持久化
- API Key 鉴权
- 文件上传安全
- URL 安全治理
- 错误码体系
- 日志与审计

### Phase C：引擎能力充分暴露

再补：

- skill-scanner 高级 analyzers 和 policy
- mcp-scanner 多模式
- nova evaluator / rule / recursive
- llm-guard 配置化

### Phase D：第三方集成能力

包括：

- webhook
- 幂等键
- callback
- OpenAPI 文档
- SDK / client 示例

### Phase E：控制台与可视化

最后再考虑：

- Web 控制台
- 报表中心
- 平台视角的管理能力

## 10. 对后续协作方式的建议

当前分工方式是合理的：

- 本文档负责需求澄清、架构边界、测试建议和实施优先级
- 后续开发代理按文档和计划实施代码改造

建议后续协作时统一遵守以下原则：

- 先补统一 API 骨架与治理能力，再扩平台界面
- 先做能力建模，再做功能堆叠
- 统一层只抽象公共语义，不压扁上游能力
- 每新增一项扫描能力时，同步补契约测试和恶意样本回归测试

## 11. 最终结论

当前项目最应该聚焦的，不是继续扩展临时设计稿中的平台概念，而是围绕四个真实可用的上游引擎，做出一套：

- 稳定
- 可治理
- 可追踪
- 可扩展
- 可供第三方调用

的统一静态扫描 API 服务。

一句话概括：

`先把 ai-scanner 做成产品级 API 服务，再把它接成平台。`
