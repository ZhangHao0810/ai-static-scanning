# Claude 实施任务拆解：统一静态扫描 API 服务

## 1. 文档目的

本文档用于给后续开发代理提供直接可执行的实施拆解。

这里不再重复展开全部评审背景，只把关键目标、边界、实施顺序和交付清单说明清楚。

实施前置阅读材料：

1. `docs/review/统一API服务-能力边界与建设建议.md`
2. `docs/review/四大引擎能力矩阵.md`

## 2. 实施目标

目标不是做大而全的平台，而是把 `ai-scanner` 做成一套面向第三方调用的统一静态扫描 API 服务。

本轮实施应优先解决：

- 统一 API 契约
- 统一任务模型
- 四大引擎能力的合理暴露
- 服务治理基础能力
- 安全与可靠性问题

## 3. 非目标

本轮不建议优先投入：

- 租户、组织、产品线、看板类平台页面
- 重管理后台
- 运行时采集
- 自研规则引擎替代上游
- 全量复制上游所有 CLI 参数

## 4. 推荐开发顺序

建议按以下顺序推进，不要跳步。

### 阶段 A：先收敛 API 设计

#### A1. 固化 v1 资源模型

建议主资源：

- `POST /v1/scans/prompt`
- `POST /v1/scans/skills`
- `POST /v1/scans/mcp`
- `GET /v1/scans/{scan_id}`
- `GET /v1/scans/{scan_id}/result`
- `GET /v1/engines`
- `GET /v1/capabilities`

#### A2. 明确同步/异步边界

- Prompt：默认同步，可选异步
- Skills：默认异步
- MCP：默认异步

#### A3. 重构统一数据模型

至少拆出：

- 扫描请求模型
- 扫描任务模型
- 统一摘要模型
- 统一 finding 模型
- 原始结果透传模型
- 错误模型

### 阶段 B：修服务治理底座

#### B1. 任务持久化

替换当前内存型任务存储。

最低要求：

- 任务状态持久化
- 结果持久化
- 任务查询稳定
- 进程重启不丢任务状态

可选实现：

- SQLite
- PostgreSQL

#### B2. 鉴权

第一版建议至少实现：

- API Key

要求：

- 请求头携带
- 可记录调用主体
- 可为后续限流、审计、配额打基础

#### B3. 限流与配额

第一版至少支持：

- 每 API Key 请求限流
- 并发任务上限
- 上传大小限制

#### B4. 审计与日志

要求记录：

- 谁发起
- 调了哪个接口
- 使用了哪些引擎
- 使用了哪些高成本 analyzer
- 成功或失败
- scan_id

### 阶段 C：修当前高风险问题

#### C1. ZIP 安全解压

当前要重点修：

- 路径穿越
- ZIP entry 数量限制
- 解压后总大小限制
- 临时目录清理

适用范围：

- Skills 上传
- MCP ZIP 上传

#### C2. 失败语义

当前不要再把引擎异常默认为 `is_safe=True`。

建议改为：

- 引擎级状态明确区分
- 聚合结果允许 `partial_success`
- 整体状态与 findings 分开表达

#### C3. 远程 URL 安全治理

必须补：

- scheme 白名单
- 内网地址限制
- SSRF 防护
- DNS 解析治理
- 请求超时

#### C4. 启动与加载可观测性

当前静默吞错较多。

要求改为：

- 适配器加载失败可见
- 路由加载失败可见
- 缺依赖可见
- 启动日志清楚

### 阶段 D：补齐四个引擎的关键能力暴露

#### D1. LLM Guard

最低应支持：

- 指定扫描器集合
- Prompt 同步扫描
- 文件内容扫描

可选后续：

- 扫描器策略配置
- 阈值配置

#### D2. Nova Proximity

最低应支持：

- Prompt 规则扫描
- Skills 扫描
- MCP 扫描
- `rule_file`
- `evaluator`
- `recursive`

注意：

- 不要把统一模型绑定在 Nova 原始结果上

#### D3. Skill Scanner

最低应支持：

- `use_behavioral`
- `use_llm`
- `enable_meta`
- `policy`
- `custom_rules`
- 单 skill 扫描
- 批量 skill 扫描

后续可扩展：

- HTML / SARIF 导出
- fail-on-severity

#### D4. MCP Scanner

最低应支持：

- remote
- stdio
- static
- config
- readiness
- behavioral

第一版可按两步走：

1. 先实现 `remote + static`
2. 再扩 `stdio + readiness + behavioral`

### 阶段 E：统一能力发现与契约透明化

建议实现两个接口：

- `GET /v1/engines`
- `GET /v1/capabilities`

至少返回：

- 引擎是否可用
- 支持的扫描对象
- 支持的输入形态
- 支持的 analyzer / 模式
- 是否需要 API Key

### 阶段 F：补测试

本轮必须同步补测试，不建议先写功能后补。

至少补：

- 接口契约测试
- 适配器集成测试
- 恶意样本回归测试
- 失败语义测试
- ZIP / URL 安全测试

## 5. 推荐任务拆分

建议将开发任务拆成以下工作包。

### 工作包 1：API 模型重构

交付物：

- 新的 `models.py`
- 新的响应模型
- 统一错误模型
- 统一状态模型

### 工作包 2：任务系统重构

交付物：

- 持久化任务存储
- 任务状态迁移逻辑
- 结果查询接口

### 工作包 3：安全治理

交付物：

- 安全解压
- URL 校验
- SSRF 防护
- 上传限制

### 工作包 4：Prompt API 重构

交付物：

- `POST /v1/scans/prompt`
- `llm-guard` 与 `nova` 的合理编排
- 同步/异步兼容

### 工作包 5：Skills API 重构

交付物：

- `POST /v1/scans/skills`
- `skill-scanner` 关键能力暴露
- `nova` 作为补盲引擎接入

### 工作包 6：MCP API 重构

交付物：

- `POST /v1/scans/mcp`
- 先接 `remote + static`
- 再扩 `stdio + readiness + behavioral`

### 工作包 7：能力发现接口

交付物：

- `/v1/engines`
- `/v1/capabilities`

### 工作包 8：鉴权与审计

交付物：

- API Key
- 基础限流
- 审计日志

### 工作包 9：测试与验收

交付物：

- 自动化测试
- 样本回归
- 基础性能测试

## 6. 代码改造时的关键约束

### 6.1 不要过度抹平上游能力

统一层应：

- 统一公共语义
- 允许 engine-specific options
- 保留 raw results

### 6.2 不要把“无 findings”直接等同于“安全”

建议对外语义优先使用：

- `no_findings`
- `findings_detected`
- `scan_failed`
- `partial_success`

### 6.3 不要继续扩旧版 demo 风格接口

建议：

- 新接口走 `/v1/*`
- 旧接口保留时应明确标记 legacy
- 避免在旧路由上持续堆功能

### 6.4 不要先做控制台驱动 API

要求：

- API 先行
- 控制台后接
- 文档优先对外描述 API，而非页面流程

## 7. 本轮建议的最小可交付范围

如果需要控制首轮范围，建议最小可交付如下：

### M1

- 新版 `v1` 数据模型
- Prompt API
- Skills API
- MCP API（仅 remote）
- 持久化任务
- API Key
- ZIP 安全治理
- URL 安全治理

### M2

- MCP static
- skill-scanner 高级 analyzer 透传
- 能力发现接口
- 测试基线

### M3

- MCP stdio
- readiness
- webhook
- 原始结果透传优化

## 8. 建议的验收清单

### 功能验收

- 可成功发起 Prompt / Skills / MCP 扫描
- 可按 scan_id 稳定查询任务与结果
- 可返回统一摘要与原始结果
- 可查询引擎能力

### 安全验收

- ZIP 路径穿越被拦截
- 非法 URL 被拒绝
- 内网目标访问被限制
- 大文件和异常输入被限制

### 稳定性验收

- 任务重启后状态不丢失
- 引擎失败时结果语义正确
- 部分成功可正常表达

### 测试验收

- 关键路径有自动化测试
- 样本回归可重复执行
- 新增适配器参数有契约测试覆盖

## 9. 最终交接说明

请将本轮开发目标理解为：

`把 ai-scanner 从多工具封装骨架，推进为面向第三方的统一静态扫描 API 服务。`

优先级原则：

1. 先做 API 契约和服务治理
2. 再做能力暴露
3. 再做高级模式扩展
4. 最后再考虑控制台或平台化表现层
