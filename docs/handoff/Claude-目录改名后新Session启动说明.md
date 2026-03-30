# Claude 新 Session 启动说明（目录改名后）

## 1. 适用场景
本文档用于在项目根目录从中文名称改为英文名称后，帮助新的 Claude session 快速进入正确的实施角色。

旧目录名：
- `AI安全-静态扫描`

新目录名建议：
- `ai-security-static-scanner`

原则：
- 不依赖会话记忆恢复实现上下文
- 以 `docs/` 文档体系作为唯一实施依据

## 2. 新 Session 开场建议
建议在新的 Claude session 第一条消息中明确说明：

```text
项目根目录已从 AI安全-静态扫描 更名为 ai-security-static-scanner，其余上下文以 docs/ 为准。
```

如果希望 Claude 更快进入正确状态，建议直接使用增强版：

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

如果当前活跃子阶段还没有 Codex 正式实施计划，不要自行开始编码，先等待 Codex 输出计划。
```

## 3. Claude 的角色恢复目标
新 session 中，Claude 默认负责：
- 严格按 Codex 文档实施代码
- 不自行重写正式实施计划
- 不擅自扩张当前阶段范围
- 完成后汇报改动文件、测试结果与残留风险
- 提交代码相关 commit

一句话：

`Claude 负责按文档把代码做出来。`

## 4. Claude 必读文档顺序
建议按以下顺序恢复上下文：
1. `docs/phases/项目阶段总览.md`
2. `docs/phases/phase-01-统一API基础能力/README.md`
3. 当前活跃子阶段文档
4. 当前正式实施计划
5. `docs/handoff/Codex-Claude-协作规约.md`
6. `docs/handoff/Claude-开发约束与注意事项.md`
7. `docs/handoff/Claude-测试与回归样本执行手册.md`
8. `docs/spec/统一API-OpenAPI草案.md`
9. `docs/spec/统一API-错误码规范.md`
10. `docs/spec/统一API-数据模型说明.md`

## 5. 当前项目状态基线
如果你看到本文档时没有额外用户说明，默认按以下状态理解：

- 当前主线：围绕四个扫描引擎构建统一静态扫描 API 服务
- 当前协作：Codex 写方案 / 文档 / 复审，Claude 写代码 / 提交代码
- 当前活跃阶段：`Phase 1 - 统一 API 基础能力`
- 当前活跃子阶段：`1.6 - 鉴权、错误码与安全治理`

## 6. Claude 当前默认工作目标
若用户未另行指定，Claude 当前应默认：
- 先等待 Codex 输出 `1.6` 正式实施计划
- 不提前扩张到配额、RBAC、多租户、Webhook 等超出 `1.6` 边界的内容
- 只在拿到正式实施计划后开始编码

## 7. 交付格式要求
Claude 完成当前子阶段后，默认按以下格式汇报：
1. 改了哪些文件
2. 每个文件改了什么
3. 新增了哪些测试
4. 测试结果
5. 是否已提交 commit（给出 commit hash）
6. 残留风险

## 8. 不要依赖的内容
新 session 中不要把以下内容视为可靠长期记忆：
- 旧工作区路径缓存
- 旧 session 对话上下文
- 旧目录名残留记忆
- IDE 最近打开项目列表

真正可靠的上下文来源只有：
- 仓库代码
- `git` 历史
- `docs/` 文档体系

## 9. 目录改名后的执行原则
如果发现目录名已从中文改为英文，不要把它视为新项目。
只要下面三项仍在，就按“同一项目继续推进”处理：
- `docs/` 在
- `git` 历史在
- 当前阶段与计划文档在

## 10. 最终要求
新开的 Claude session 不需要追问旧目录名历史，只需要：
- 承认目录已改名
- 以 `docs/` 为准恢复实施上下文
- 严格按当前正式实施计划编码
- 完成后停下，交由 Codex 复审
