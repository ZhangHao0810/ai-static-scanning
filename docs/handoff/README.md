# Handoff 文档说明

本目录用于存放面向后续开发代理的交接材料。

当前建议的文档分层如下：

- `docs/review/`
  - 放分析、评审、能力边界、架构判断
  - 更适合作为需求分析、架构评审、测试规划输入
- `docs/plan/`
  - 放正式实施计划
  - 当前默认由 `Codex` 编写，作为 Claude 的直接实施依据
- `docs/handoff/`
  - 放实施拆解、执行顺序、开发约束、验收清单、测试执行手册
  - 更适合作为 Claude 或其他开发代理的直接执行输入

## 建议阅读顺序

如果是开发代理接手实施，建议按以下顺序阅读：

1. `docs/review/统一API服务-能力边界与建设建议.md`
2. `docs/review/四大引擎能力矩阵.md`
3. 对应的 `docs/plan/phase-xx-x.x-Codex-实施计划.md`
4. `docs/handoff/Claude-API服务实施任务拆解.md`
5. `docs/handoff/Claude-开发约束与注意事项.md`
6. `docs/handoff/Claude-测试与回归样本执行手册.md`

说明：
- 历史阶段若只有 `Claude` 计划文档，则继续以历史文档为准
- 当前及后续新阶段，默认以 `Codex` 计划文档为准

## 使用原则

- `review` 不等于待办清单
- `plan` 用于存放“本次准备怎么做”
- `handoff` 不重复展开全部分析背景
- `Claude-测试与回归样本执行手册.md` 中的根目录 `testdata/` 是默认优先复用的测试样本来源

## 命名建议

后续交接文档建议命名为：

- `Claude-xxx实施任务拆解.md`
- `Claude-xxx开发约束.md`
- `Claude-xxx验收清单.md`

这样可以和分析类文档保持明显区分。

## 协作规约

建议所有新 session 在开始工作前优先阅读：

- `docs/handoff/Codex-Claude-协作规约.md`
