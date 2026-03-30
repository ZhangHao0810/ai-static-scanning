# Codex 新 Session 启动说明（目录改名后）

## 1. 适用场景
本文档用于在项目根目录从中文名称改为英文名称后，帮助新的 Codex session 快速恢复上下文。

旧目录名：
- `AI安全-静态扫描`

新目录名建议：
- `ai-security-static-scanner`

原则：
- 不依赖会话记忆恢复项目上下文
- 以仓库内 `docs/` 文档体系作为唯一长期上下文来源

## 2. 新 Session 开场建议
建议在新的 Codex session 第一条消息中明确说明：

```text
项目根目录已从 AI安全-静态扫描 更名为 ai-security-static-scanner，其余上下文以 docs/ 为准。
```

如果希望恢复效果更稳，建议直接使用增强版：

```text
项目根目录已从 AI安全-静态扫描 更名为 ai-security-static-scanner，其余上下文以 docs/ 为准。
当前协作规约：
- Codex 负责需求、架构、测试、计划、复审、docs commit
- Claude 负责代码实施、代码 commit

当前活跃阶段：
- Phase 1 / 1.6 - 鉴权、错误码与安全治理

开始前请优先阅读：
1. docs/phases/项目阶段总览.md
2. docs/phases/phase-01-统一API基础能力/README.md
3. docs/phases/phase-01-统一API基础能力/1.6-鉴权-错误码与安全治理.md
4. docs/spec/统一API-错误码规范.md
5. docs/handoff/Codex-Claude-协作规约.md
```

## 3. Codex 的角色恢复目标
新 session 中，Codex 默认负责：
- 阅读代码现状
- 阅读 `docs/` 恢复当前主线
- 判断当前项目推进到哪个阶段
- 编写正式实施计划
- 复审 Claude 实现结果
- 回填阶段状态文档
- 提交 `docs/` 下文档 commit

一句话：

`Codex 负责想清楚、写清楚、审清楚。`

## 4. 必读文档顺序
建议按以下顺序恢复上下文：
1. `docs/README.md`
2. `docs/phases/项目阶段总览.md`
3. `docs/phases/phase-01-统一API基础能力/README.md`
4. 当前活跃子阶段文档
5. 当前正式实施计划
6. `docs/handoff/Codex-Claude-协作规约.md`
7. `docs/review/统一API服务-能力边界与建设建议.md`
8. `docs/review/四大引擎能力矩阵.md`
9. `docs/spec/统一API-OpenAPI草案.md`
10. `docs/spec/统一API-错误码规范.md`
11. `docs/spec/统一API-数据模型说明.md`

## 5. 当前项目状态基线
如果你看到本文档时没有额外用户说明，默认按以下状态理解：

- 当前主线：围绕四个扫描引擎构建统一静态扫描 API 服务
- 当前协作：Codex 写方案 / 文档 / 复审，Claude 写代码 / 提交代码
- 当前活跃阶段：`Phase 1 - 统一 API 基础能力`
- 当前活跃子阶段：`1.6 - 鉴权、错误码与安全治理`

## 6. 当前优先工作
若用户未另行指定，Codex 当前优先工作应是：
- 围绕 `1.6 - 鉴权、错误码与安全治理` 进行分析、计划与文档维护
- 先输出 `1.6` 正式实施计划，再推动 Claude 实施
- 在 `1.6` 完成前，Phase 1 仍视为 `in_progress`

## 7. 不要依赖的内容
新 session 中不要把以下内容视为可靠长期记忆：
- 旧工作区路径缓存
- 旧 session 对话上下文
- 模型对目录名的残留印象
- IDE 最近打开项目历史

真正可靠的上下文来源只有：
- 仓库代码
- `git` 历史
- `docs/` 文档体系

## 8. 目录改名后的判断原则
如果发现：
- 根目录名变了
- 工作区路径变了
- VSCode 最近打开记录变了

但只要下面三项仍在，就按“项目上下文未丢失”处理：
- `docs/` 在
- `git` 历史在
- 当前阶段文档在

## 9. 最终要求
新开的 Codex session 不需要追问旧目录名历史，只需要：
- 承认目录已改名
- 以 `docs/` 为准恢复上下文
- 按协作规约继续推进当前阶段
