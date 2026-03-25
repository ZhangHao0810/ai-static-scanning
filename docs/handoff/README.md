# Handoff 文档说明

本目录用于存放面向后续开发代理的交接材料。

当前建议的文档分层如下：

- `docs/review/`
  - 放分析、评审、能力边界、架构判断
  - 更适合作为需求分析、架构评审、测试规划输入
- `docs/plan/`
  - 放正式实施计划
  - 更适合归档 Claude 输出的阶段/子阶段实施计划
- `docs/handoff/`
  - 放实施拆解、执行顺序、开发约束、交接清单
  - 更适合作为 Claude 或其他开发代理的直接执行输入

## 建议阅读顺序

如果是开发代理接手实施，建议按以下顺序阅读：

1. `docs/review/统一API服务-能力边界与建设建议.md`
2. `docs/review/四大引擎能力矩阵.md`
3. 对应的 `docs/plan/phase-xx-x.x-Claude-实施计划.md`
4. `docs/handoff/Claude-API服务实施任务拆解.md`

## 使用原则

- `review` 不等于待办清单
- `plan` 用于存放“本次准备怎么做”
- `handoff` 不重复展开全部分析背景
- 后续若有新的开发阶段，可继续在本目录下按主题新增交接材料

## 命名建议

后续交接文档建议命名为：

- `Claude-xxx实施任务拆解.md`
- `Claude-xxx开发约束.md`
- `Claude-xxx验收清单.md`

这样可以和分析类文档保持明显区分
