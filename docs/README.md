# Docs 导航说明

## 1. 文档目的

本文件用于作为 `docs/` 目录的总入口，帮助新接手的代理或成员快速理解：

- 当前有哪些文档类型
- 各目录分别放什么
- 先看哪些文档
- 哪些文档是分析材料，哪些文档是实施材料，哪些文档是接口契约材料

如果没有这个入口，新接手的代理很容易被 `design`、`research`、`plan`、`review`、`handoff`、`spec` 混合信息干扰。

## 2. 当前建议的阅读原则

### 2.1 先看主线，再看扩展

当前项目的主线不是优先围绕平台设计稿推进，而是：

`围绕四个扫描引擎构建统一的静态扫描 API 服务。`

因此，新接手的代理不要先从 `docs/design/` 开始，而应优先阅读：

1. `docs/phases/`
2. `docs/review/`
3. `docs/handoff/`
4. `docs/spec/`

### 2.2 design 文档的使用原则

`docs/design/` 下的内容主要作为：

- 背景灵感
- 临时方案草图
- 产品原型参考

它们不是当前主线开发的最高约束来源。

如与 `review / handoff / spec` 中的新文档冲突，应优先以新的主线文档为准。

## 3. 目录说明

### `docs/research/`

用途：

- 前期调研材料
- 上游工具能力测试记录
- 方案对比与研究笔记

适合在以下场景阅读：

- 理解某个上游工具的背景和生态
- 查找工具能力来源
- 了解之前的调研结论

### `docs/plan/`

用途：

- 阶段性实施计划
- 项目推进思路
- Codex 输出的正式实施计划归档（历史阶段可能含 Claude 旧计划）

注意：

- 计划文档可能早于当前主线澄清
- 阅读时需要结合 `review` 中的最新结论一起理解
- 建议正式实施计划统一放在这里；当前默认由 Codex 编写，Claude 直接按计划实施
- 建议所有计划文件名都带阶段号，最好同时带子阶段号

### `docs/design/`

用途：

- 临时原型
- 架构草图
- 平台概念设计

注意：

- 不是当前主线开发的直接实现依据
- 只能作为参考，不应直接替代需求与架构结论

### `docs/scan-results/`

用途：

- 历史扫描报告样例
- 结果展示参考

适合用于：

- 观察报告风格
- 人工比对扫描结果

不建议直接把这些 HTML 报告当成唯一自动化断言来源。

### `docs/review/`

用途：

- 当前主线的分析结论
- 架构判断
- 能力边界整理
- 测试与风险视角的审视

适合谁看：

- 需求分析代理
- 架构评审代理
- 测试规划代理
- 开发代理在开始编码前建立全局认知

### `docs/phases/`

用途：

- 管理项目阶段
- 管理子阶段
- 标记当前推进状态
- 标记当前流程状态
- 为新 session 提供工作入口

适合谁看：

- 任何新接手的代理
- 需要确认当前做到哪一步的人
- 需要决定下一个子阶段的人

### `docs/handoff/`

用途：

- 给开发代理的直接实施材料
- 开发顺序
- 工作包拆解
- 验收清单
- 测试执行手册

适合谁看：

- Claude
- 任何直接负责实现或改造代码的开发代理

### `docs/spec/`

用途：

- 接口契约草案
- 数据模型草案
- 错误码规范
- 后续 API 协议说明

适合谁看：

- 开发代理
- 接口设计代理
- 测试代理
- 第三方接入方的内部对齐

## 4. 推荐阅读顺序

### 4.1 新接手代理的最短路径

建议按以下顺序阅读：

1. `docs/README.md`
2. `docs/phases/项目阶段总览.md`
3. 当前活跃 `phase-xx/README.md`
4. 当前目标子阶段文档
5. 当前对应的 `docs/plan/phase-xx-x.x-Codex-实施计划.md`（如果存在；历史阶段可能仍保留 Claude 计划文档）
6. `docs/review/统一API服务-能力边界与建设建议.md`
7. `docs/review/四大引擎能力矩阵.md`
8. `docs/handoff/Claude-API服务实施任务拆解.md`
9. `docs/handoff/Claude-API服务验收清单.md`
10. `docs/spec/统一API-OpenAPI草案.md`
11. `docs/spec/统一API-错误码规范.md`
12. `docs/spec/统一API-数据模型说明.md`
13. `docs/handoff/Claude-测试与回归样本执行手册.md`
14. `docs/handoff/Claude-开发约束与注意事项.md`

### 4.2 开发代理的推荐顺序

如果目标是直接开始开发，建议：

1. 先看 `phases`
2. 再看 `plan`
3. 再看 `review`
4. 再看 `handoff`
5. 最后看 `spec`

原因：

- `phases` 解决“当前应该推进哪一步”
- `plan` 解决“这一步准备怎么做”
- `review` 解决“为什么这样做”
- `handoff` 解决“先做什么、后做什么”
- `spec` 解决“接口大致长什么样”

## 5. 当前主线材料清单

### Phases

- `docs/phases/README.md`
- `docs/phases/项目阶段总览.md`
- `docs/phases/templates/阶段模板.md`
- `docs/phases/templates/子阶段模板.md`
- `docs/phases/phase-01-统一API基础能力/README.md`
- `docs/phases/phase-01-统一API基础能力/1.1-统一数据模型与状态语义.md`
- `docs/phases/phase-01-统一API基础能力/1.2-任务持久化与任务接口.md`
- `docs/phases/phase-01-统一API基础能力/1.3-Prompt-API-v1.md`
- `docs/phases/phase-01-统一API基础能力/1.4-Skills-API-v1.md`
- `docs/phases/phase-01-统一API基础能力/1.5-MCP-API-Remote-v1.md`
- `docs/phases/phase-01-统一API基础能力/1.6-鉴权-错误码与安全治理.md`
- `docs/phases/phase-01-统一API基础能力/1.7-测试与回归基线.md`

### Plan

- `docs/plan/README.md`
- `docs/plan/phase-xx-x.x-Codex-实施计划.md`（按实际新增；历史阶段可能仍保留 Claude 旧计划）

### Review

- `docs/review/统一API服务-能力边界与建设建议.md`
- `docs/review/四大引擎能力矩阵.md`

### Handoff

- `docs/handoff/README.md`
- `docs/handoff/Claude-API服务实施任务拆解.md`
- `docs/handoff/Claude-API服务验收清单.md`
- `docs/handoff/Claude-测试与回归样本执行手册.md`
- `docs/handoff/Claude-开发约束与注意事项.md`
- `docs/handoff/新Session启动提示模板.md`

### Spec

- `docs/spec/README.md`
- `docs/spec/统一API-OpenAPI草案.md`
- `docs/spec/统一API-错误码规范.md`
- `docs/spec/统一API-数据模型说明.md`

## 6. 新文档放置建议

后续新增文档时，建议按以下规则放置：

- 阶段与子阶段管理类：放 `phases`
- 正式实施计划类：放 `plan`
- 分析和判断类：放 `review`
- 实施与交接类：放 `handoff`
- 协议与接口类：放 `spec`
- 临时视觉草图和页面原型：放 `design`
- 调研和上游工具研究：放 `research`

## 7. 最终说明

如果新接手代理时间有限，只看三份文档也可以快速进入状态：

1. `docs/review/统一API服务-能力边界与建设建议.md`
2. `docs/phases/项目阶段总览.md`
3. 当前活跃子阶段文档

一句话概括：

`phases 负责定当前在哪一步，review 负责想清楚，handoff 负责做清楚，spec 负责说清楚。`


## 协作补充

当前项目默认遵循：

- `Codex` 负责方案、文档、复审，以及 `docs/` 下文档 commit
- `Claude` 负责代码实现，以及代码相关 commit

详见：

- `docs/handoff/Codex-Claude-协作规约.md`
