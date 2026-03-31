# Phase 01 / 1.8 Codex 实施计划：legacy 接口下线与移除

本文档由 Codex 编写，作为 `1.8 - legacy 接口下线与移除` 的正式实施计划；Claude 后续只按本文档实施代码与测试，不自行扩张范围，也不重写退役方案。

## 0. 前置条件

- `1.1-1.7` 已完成，`/v1/*` 主路径和回归基线已通过当前阶段复审
- `1.7` 已确认：`pytest tests/` 可作为 `/v1/*` 的全量回归命令
- 当前仓库仍保留 legacy `/api/*` 路由与旧任务存储实现，存在双轨并存状态

## 1. 本次交付目标

`1.8` 的目标不是继续建设新接口，而是有边界地退役旧接口：

- 删除运行时仍暴露的 legacy `/api/*` 路由
- 删除仅被 legacy 路由使用的旧实现与旧任务存储
- 将自动化测试从“legacy 不误伤”切换为“legacy 已下线”
- 确保删除后 `/v1/*` 主路径回归不受影响

## 2. 本次范围与非范围

### 2.1 本次要做

- 从应用入口移除 legacy router 注册
- 删除 legacy 路由文件
- 删除仅服务 legacy 路由的 `task_store.py`
- 调整测试，移除对 legacy `/api/*` 存活的依赖
- 新增或改写测试，明确断言 legacy `/api/*` 已下线

### 2.2 本次不做

- 不改 `/v1/*` 契约、字段、错误码、鉴权规则
- 不删除 `models.py`
- 不删除 adapters 依赖的 legacy 扫描结果模型
- 不重构 `api_errors.py` 的 `/v1/*` 与非 `/v1/*` 分流逻辑
- 不顺手推进 Phase 2 / Phase 3 能力
- 不在本轮由 Claude 修改 `docs/` 基线文档

## 3. 当前现状判断

### 3.1 当前仍暴露的 legacy 入口

当前运行时 legacy `/api/*` 入口主要来自：

- `ai-scanner/routers/health.py`
  - `GET /api/health`
  - `GET /api/scanners`
- `ai-scanner/routers/tasks.py`
  - `GET /api/task/{task_id}`
  - `GET /api/tasks`
- `ai-scanner/routers/prompt.py`
  - `POST /api/scan/prompt`
  - `POST /api/scan/prompt/file`
- `ai-scanner/routers/skills.py`
  - `POST /api/scan/skills`
- `ai-scanner/routers/mcp.py`
  - `POST /api/scan/mcp/remote`
  - `POST /api/scan/mcp/package`

### 3.2 当前 legacy 入口注册点

`ai-scanner/main.py` 中仍直接注册了这些 legacy 路由：

- `app.include_router(health.router)`
- `app.include_router(tasks.router)`
- `app.include_router(prompt.router)`
- `app.include_router(skills.router)`
- `app.include_router(mcp.router)`

这说明 legacy `/api/*` 仍然真实对外暴露，并非仅文档残留。

### 3.3 当前与 legacy 强绑定的旧实现

以下文件当前只被 legacy 路由使用，可作为 1.8 删除候选：

- `ai-scanner/task_store.py`
- `ai-scanner/routers/health.py`
- `ai-scanner/routers/tasks.py`
- `ai-scanner/routers/prompt.py`
- `ai-scanner/routers/skills.py`
- `ai-scanner/routers/mcp.py`

### 3.4 当前不能误删的共享模块

虽然名字里仍带“legacy”语义，但以下内容仍被 `/v1/*` 或 adapters 复用，本轮不能删除：

- `ai-scanner/models.py`
  - adapters 仍依赖 `ScanCategory`、`ScannerResult`、`UnifiedFinding` 等模型
  - `/v1/*` 转换层也仍依赖 legacy `ScannerResult`
- `ai-scanner/api_errors.py`
  - 当前承担 `/v1/*` 统一错误结构治理
- `ai-scanner/auth.py`
  - 当前承担 `/v1/*` 鉴权
- `ai-scanner/routers/v1_*`
  - 当前主线路由，不在 1.8 删除范围内

## 4. 关键实施决策

### 4.1 一次性删除 legacy 运行时入口，不保留“半退役”状态

本轮不采用“仅隐藏文档、不删代码”或“只删一部分 legacy 路由”的做法。

原因：
- 继续保留运行时入口会延长双轨并存状态
- 会让 README、测试、实际行为持续分叉
- 会增加后续回归定位成本

### 4.2 用“legacy 已下线”测试替代“legacy 不误伤”测试

`1.6` 时为了避免误伤，需要保留：
- legacy `/api/*` 存活
- 且错误处理不被 `/v1/*` 治理逻辑污染

进入 `1.8` 后，目标已变化：
- 不再验证 legacy 是否保留原行为
- 改为验证 legacy 入口已从运行时移除
- 同时保证 `/v1/*` 不受影响

### 4.3 不在本轮清理共享数据模型

`models.py` 虽然承载了旧扫描结果模型，但这些模型仍被：
- adapters
- `/v1/*` 转换层
- 部分现有测试

直接删除会把“legacy 路由下线”演变成“底层模型体系重构”，超出 1.8 范围。

## 5. 建议改动文件

### 5.1 必改

- `ai-scanner/main.py`
- `ai-scanner/tests/test_auth_v1.py`

### 5.2 建议删除

- `ai-scanner/routers/health.py`
- `ai-scanner/routers/tasks.py`
- `ai-scanner/routers/prompt.py`
- `ai-scanner/routers/skills.py`
- `ai-scanner/routers/mcp.py`
- `ai-scanner/task_store.py`

### 5.3 允许新增

如需要让测试意图更清晰，可新增：

- `ai-scanner/tests/test_legacy_routes_removed.py`

也可以不新建文件，而是在 `test_auth_v1.py` 中替换原 `legacy` 相关测试；由 Claude 结合当前测试组织方式决定。

## 6. 测试口径

### 6.1 必须覆盖

- `/api/health` 已不存在
- `/api/scanners` 已不存在
- `/api/task/{id}` 已不存在
- `/api/tasks` 已不存在
- `/api/scan/prompt` 已不存在
- `/api/scan/prompt/file` 已不存在
- `/api/scan/skills` 已不存在
- `/api/scan/mcp/remote` 已不存在
- `/api/scan/mcp/package` 已不存在
- `/v1/*` 现有主回归集仍通过

### 6.2 测试策略建议

优先断言：
- `404` 或运行时未注册行为
- `/v1/*` 路由仍按原契约工作
- 不再保留任何“legacy 存活且不误伤”的验收前提

避免：
- 把本轮测试做成新的 `/v1/*` 功能扩展
- 顺手新增与 1.8 无关的治理逻辑测试

## 7. 实施顺序

建议 Claude 严格按以下顺序实施：

1. 先移除 `main.py` 中 legacy router 注册
2. 再删除 5 个 legacy 路由文件与 `task_store.py`
3. 再运行静态搜索，确认仓库代码内不再有运行时 legacy router 引用
4. 再把测试从“legacy 不误伤”改成“legacy 已下线”
5. 最后执行 `/v1/*` 主回归，确认删除未影响当前主线

## 8. 完成判断

`1.8` 代码实施可视为完成，当且仅当：

- `main.py` 不再注册 legacy `/api/*` 路由
- legacy 路由文件与 `task_store.py` 已删除
- 自动化测试不再依赖 legacy `/api/*` 存活
- 有明确测试证明 legacy 入口已下线
- `/v1/*` 回归通过

## 9. Claude 执行要求

Claude 本轮只负责：

- 严格按本计划删除 legacy 路由与旧任务存储
- 调整测试并汇报 legacy 下线后的回归结果
- 提交 code commit

Claude 本轮不负责：

- 删除 `models.py`
- 重构 adapters
- 修改 `docs/` 基线文档
- 顺手做后续 Phase 2 / 3 / 4 工作
