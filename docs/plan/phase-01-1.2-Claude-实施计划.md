# Phase 01 / 1.2 Claude 实施计划：任务持久化与任务接口

## 0. 前置条件

- 1.1 已完成：`models_v1.py` 已落地，74 tests passed
- 本计划严格基于以下文档约束：
  - `docs/phases/phase-01-统一API基础能力/1.2-任务持久化与任务接口.md`
  - `docs/plan/phase-01-1.2-Codex-开工说明与审查要求.md`
  - `docs/spec/统一API-数据模型说明.md`
  - `docs/spec/统一API-OpenAPI草案.md`
  - `docs/handoff/Claude-开发约束与注意事项.md`
  - `docs/handoff/Claude-API服务验收清单.md`

## 1. 本次范围与交付口径

### 1.1 交付定位

本次 1.2 交付的是 **"仓储 + 查询能力 + 内部生命周期 helper"**，不含真实扫描执行。

原因：将真实扫描路由接入统一任务系统需要同时改造适配器返回值（从 legacy `ScannerResult` 到 v1 `EngineResult`），属于 1.3-1.5 的范围。如果在 1.2 中强行接入一个扫描路径，会导致适配器改造、路由改造、任务系统三件事混在一起，违背"先任务系统再接引擎"的实施顺序约束（`Claude-开发约束与注意事项.md` §8）。

**但为了避免"测试可用、真实流程不可用"的风险**，本次额外提供：

- `create_scan_task()` / `start_scan_task()` / `complete_scan_task()` / `fail_scan_task()` 四个内部 helper，封装完整的任务生命周期（创建 → 标记运行 → 写入结果/标记失败）
- 路由层测试中使用这些 helper 注入真实任务数据，验证端到端查询链路
- 1.3（Prompt API）启动时，第一件事就是调用这些 helper 接入，预期零额外仓储改造

### 1.2 验收口径

1.2 验收标准为：

- 任务创建后可持久化保存（通过 helper 验证）
- 能按 `scan_id` 查询任务状态（`GET /v1/scans/{scan_id}`）
- 能在终态后查询结构化结果（`GET /v1/scans/{scan_id}/result`）
- 进程重启后核心任务信息不丢失
- 未完成任务不会被错误表达为已完成或安全
- helper 函数可供 1.3 直接调用

**不以"存在真实扫描生产者"作为 1.2 验收阻塞项。**

### 1.3 做

- 任务仓储抽象层（`ScanTaskRepository` 协议）
- SQLite 持久化实现
- v1 任务查询路由：`GET /v1/scans/{scan_id}` 和 `GET /v1/scans/{scan_id}/result`
- 任务状态流转规则与守卫
- 任务生命周期 helper（create / start / complete / fail）
- 对应测试

### 1.4 不做

- 多租户隔离
- 分布式队列或复杂调度
- webhook 回调
- 配额、限流、审计
- Skills / MCP 高级能力透传
- UI / 控制台能力
- 改写现有 legacy `/api/` 路由（保持原样）

---

## 2. 持久化方案

### 2.1 选择：SQLite + aiosqlite

**理由：**

- 零部署依赖，无需安装额外数据库服务
- 文件级持久化，进程重启后数据保留
- Python 标准库内置 `sqlite3`，`aiosqlite` 提供异步兼容
- 当前阶段是单进程部署，SQLite 完全满足并发需求
- 后续如需升级到 PostgreSQL，仓储抽象层可以平滑切换

**不选 JSON 文件的理由：**

- 并发写入不安全
- 无查询索引能力
- 随数据增长性能退化严重

**不选 Redis / PostgreSQL 的理由：**

- 当前阶段引入外部服务增加部署复杂度
- 违背"适合当前阶段"原则

### 2.2 数据生命周期

- 任务记录永久保留（后续可按需加 TTL 清理，本次不做）
- 结果记录永久保留
- 数据库文件默认路径：`ai-scanner/data/scans.db`（可通过 config 配置）

### 2.3 任务记录与结果记录：分离

任务元数据和扫描结果分为两张表：

**`scan_tasks` 表（任务元数据）**

| 列 | 类型 | 说明 |
|----|------|------|
| `scan_id` | TEXT PK | UUID |
| `scan_type` | TEXT NOT NULL | prompt / skills / mcp |
| `status` | TEXT NOT NULL | 任务状态 |
| `created_at` | TEXT NOT NULL | ISO 8601 |
| `started_at` | TEXT | ISO 8601, 可空 |
| `finished_at` | TEXT | ISO 8601, 可空 |
| `request_meta` | TEXT | JSON 序列化 |
| `error` | TEXT | 顶层错误信息, 可空 |

**`scan_results` 表（扫描结果）**

| 列 | 类型 | 说明 |
|----|------|------|
| `scan_id` | TEXT PK FK | 外键关联 scan_tasks |
| `result_json` | TEXT NOT NULL | ScanResult 完整 JSON |

**分离理由：**

- 任务元数据轻量，高频查询（轮询状态）
- 结果数据重量级（findings、raw_results 可能很大）
- 分离后查询任务状态不需要加载完整结果
- 符合 spec 中 `GET /v1/scans/{id}` 返回轻量任务 vs `GET /v1/scans/{id}/result` 返回完整结果的设计

### 2.4 进程重启后必须保留的信息

- 全部任务元数据（scan_id、scan_type、status、时间戳、error）
- 全部已完成任务的扫描结果
- 重启后处于 `running` 状态的任务应标记为 `failed`（异常中断），不能继续显示为 `running`
- 重启后处于 `queued` 状态的任务同样标记为 `failed`（见 §4.3 说明）

---

## 3. 状态机定义

### 3.1 状态枚举

复用 `models_v1.ScanStatus`：

```
queued → running → completed
                 → partial_success
                 → failed
         cancelled（从 queued 直接到 cancelled）
```

### 3.2 合法状态流转

| 当前状态 | 可流转到 |
|----------|----------|
| `queued` | `running`, `cancelled`, `failed` |
| `running` | `completed`, `partial_success`, `failed` |
| `completed` | （终态） |
| `partial_success` | （终态） |
| `failed` | （终态） |
| `cancelled` | （终态） |

### 3.3 终态

`completed`、`partial_success`、`failed`、`cancelled` 均为终态，进入后不可再变更。

### 3.4 partial_success 与 failed 的区分

- **`partial_success`**：至少有一个引擎成功 completed，但有其他引擎 failed / unavailable / skipped。有部分可用结果但不完整。
- **`failed`**：所有引擎都失败/不可用，或任务级异常（如 ZIP 解压失败、无可用引擎），没有任何有效结果。

判定逻辑由 `ScanSummary.compute()` 中的 `ResultSemantics` 驱动：
- `scan_failed` → 任务状态 `failed`
- `partial_success` → 任务状态 `partial_success`
- `no_findings` / `findings_detected` → 任务状态 `completed`

### 3.5 任务状态与引擎状态的解耦

- **任务状态** (`ScanStatus`)：顶层，表达整个扫描任务的生命周期。由仓储层维护。
- **引擎状态** (`EngineStatus`)：逐引擎，表达单个引擎的执行情况。存储在 `ScanResult.engine_results` 中。
- 任务层不感知引擎细节，只知道"全部完成 / 部分失败 / 全部失败"。
- 从引擎结果到任务状态的映射关系，由业务层（扫描执行协调器）在写入结果时确定，而非仓储层自行推断。

---

## 4. 仓储抽象设计

### 4.1 协议定义

```python
# ai-scanner/repositories/base.py

class ScanTaskRepository(Protocol):
    async def save_task(self, task: ScanTask) -> None: ...
    async def get_task(self, scan_id: str) -> ScanTask | None: ...
    async def update_task(self, task: ScanTask) -> None: ...
    async def list_tasks(self, limit: int = 50, offset: int = 0) -> list[ScanTask]: ...
    async def save_result(self, scan_id: str, result: ScanResult) -> None: ...
    async def get_result(self, scan_id: str) -> ScanResult | None: ...
    async def recover_interrupted(self) -> int: ...
```

### 4.2 状态流转守卫

仓储层在 `update_task` 时校验状态流转合法性。非法流转（如 completed → running）抛出异常，不允许静默成功。

### 4.3 recover_interrupted

启动时调用。将所有 `status IN ('running', 'queued')` 的任务标记为 `failed`，设置 `finished_at` 和 `error`。返回受影响行数。

**为什么 queued 也要恢复：**

当前架构中，任务从 `queued` 到 `running` 的转换发生在同一进程的 `asyncio.create_task` 回调中。如果进程在任务创建后、回调执行前崩溃，queued 任务将永远没有执行者来推动它。当前阶段没有外部队列或调度器来重新分派这类任务，因此 queued 任务在重启后与 running 任务一样属于"中断任务"。

恢复时的 error 信息区分来源：
- 原 `running` → `error = "Process interrupted while running"`
- 原 `queued` → `error = "Process interrupted before execution"`

这样调用方可以区分是"执行中崩溃"还是"未开始就崩溃"。

---

## 5. SQLite 实现

### 5.1 文件

`ai-scanner/repositories/sqlite.py`

### 5.2 初始化

- 启动时自动创建 `data/` 目录和数据库文件
- 自动建表（`CREATE TABLE IF NOT EXISTS`）
- 启用 WAL 模式提升并发读性能

### 5.3 序列化

- `ScanTask` ↔ 行记录：字段直接映射
- `ScanResult` ↔ `result_json`：Pydantic `model_dump_json()` / `model_validate_json()`
- `request_meta` ↔ JSON 字符串：`json.dumps()` / `json.loads()`

---

## 6. 接口设计

### 6.1 GET /v1/scans/{scan_id} — 查询任务状态

**成功响应 (200)**

返回 `ScanTask` 模型：

```json
{
  "scan_id": "scan_789",
  "scan_type": "mcp",
  "status": "running",
  "created_at": "2026-03-25T12:00:00Z",
  "started_at": "2026-03-25T12:00:02Z",
  "finished_at": null,
  "request_meta": { "engines": ["mcp_scanner", "nova"] },
  "error": null
}
```

**错误响应**

| 场景 | HTTP | 错误码 | 说明 |
|------|------|--------|------|
| scan_id 不存在 | 404 | `SCAN_NOT_FOUND` | "Scan task not found" |

### 6.2 GET /v1/scans/{scan_id}/result — 查询扫描结果

**成功响应 (200)** — 仅当任务处于终态（completed / partial_success / failed）时：

返回 `ScanResult` 模型：

```json
{
  "scan_id": "scan_789",
  "scan_type": "mcp",
  "status": "completed",
  "summary": { ... },
  "findings": [ ... ],
  "engine_results": [ ... ],
  "raw_results": { ... },
  "warnings": []
}
```

**错误响应**

| 场景 | HTTP | 错误码 | 说明 |
|------|------|--------|------|
| scan_id 不存在 | 404 | `SCAN_NOT_FOUND` | "Scan task not found" |
| 任务未完成（queued / running） | 409 | `SCAN_NOT_READY` | "Scan is still in progress" |
| 任务为 failed 但无结果记录 | 200 | — | 返回状态为 failed 的最小 ScanResult（空 findings、scan_failed 摘要） |

**关键语义：未完成任务查结果返回 409，而非空结果或伪安全结果。这是防止"未完成被误读为安全"的核心防线。**

### 6.3 GET /v1/scans — 本次不暴露

主规格（OpenAPI 草案 §5）的本阶段必需接口为 `GET /v1/scans/{scan_id}` 和 `GET /v1/scans/{scan_id}/result`。列表接口不在必需清单中。

**本次决定：不暴露 `GET /v1/scans` 路由。** 仓储层保留 `list_tasks` 方法供内部调试和后续集成使用，但不注册为 v1 公开接口，避免在未更新 spec 的情况下引入契约外接口。

如后续需要，可在更新 `docs/spec/统一API-OpenAPI草案.md` 后一并暴露。

### 6.4 任务创建与生命周期 helper

本次不单独暴露"创建任务" API。任务由后续 1.3-1.5 的 `POST /v1/scans/prompt`、`POST /v1/scans/skills`、`POST /v1/scans/mcp` 路由在内部通过 helper 创建。

本次提供四个内部辅助函数，封装完整任务生命周期，供后续路由零改造接入：

```python
# ai-scanner/repositories/helpers.py

async def create_scan_task(
    repo: ScanTaskRepository,
    scan_type: ScanType,
    request_meta: dict,
) -> ScanTask:
    """创建任务并持久化，返回 queued 状态的 ScanTask。"""

async def start_scan_task(
    repo: ScanTaskRepository,
    scan_id: str,
) -> None:
    """将任务从 queued 转为 running，设置 started_at。

    职责边界：queued → running 的唯一入口。
    调用时机：1.3+ 扫描路由在实际开始执行引擎前调用。
    守卫：若当前状态非 queued，仓储层抛异常。
    """

async def complete_scan_task(
    repo: ScanTaskRepository,
    scan_id: str,
    result: ScanResult,
    status: ScanStatus,  # completed / partial_success
) -> None:
    """标记任务完成（含 partial_success），写入结果。"""

async def fail_scan_task(
    repo: ScanTaskRepository,
    scan_id: str,
    error: str,
    result: ScanResult | None = None,
) -> None:
    """标记任务失败，可选写入部分结果。"""
```

**生命周期覆盖说明：**

| 转换 | 负责 helper | 备注 |
|------|------------|------|
| → queued | `create_scan_task` | 创建即 queued |
| queued → running | `start_scan_task` | 扫描路由执行前调用 |
| running → completed/partial_success | `complete_scan_task` | 写入结果 |
| running → failed | `fail_scan_task` | 可选写入部分结果 |
| queued → failed | `fail_scan_task` | 适用于创建后立即失败（如参数校验后发现无可用引擎） |
| queued → cancelled | 本次不提供 helper | 当前无调度取消场景，留待后续 |
| 中断恢复 | `recover_interrupted` | 启动时处理 running/queued 僵尸 |

---

## 7. 与三类扫描入口的衔接

### 7.1 通用任务层维护的字段

| 字段 | 说明 | 谁写入 |
|------|------|--------|
| `scan_id` | UUID | 任务创建时 |
| `scan_type` | prompt/skills/mcp | 任务创建时 |
| `status` | 状态流转 | 仓储层 |
| `created_at` | 创建时间 | 任务创建时 |
| `started_at` | 开始时间 | 执行协调器 |
| `finished_at` | 结束时间 | 执行协调器 |
| `request_meta` | 请求摘要 | 各扫描路由 |
| `error` | 顶层错误 | 执行协调器 |

### 7.2 各扫描类型补充的字段

`request_meta` 的内容由各扫描路由决定：

- **Prompt**：`{"engines": [...], "text_length": 128}`
- **Skills**：`{"engines": [...], "filename": "skills.zip", "input_mode": "zip"}`
- **MCP**：`{"engines": [...], "target_mode": "remote", "server_url": "https://..."}`

### 7.3 后续路由接入方式

1.3-1.5 的扫描路由接入统一任务系统的模式：

```python
# 伪代码 — 扫描路由模板
task = await create_scan_task(repo, ScanType.PROMPT, meta)
await start_scan_task(repo, task.scan_id)  # queued → running
# 同步模式：执行引擎 → complete_scan_task / fail_scan_task
# 异步模式：提交后台任务（内含 start → complete/fail），立即返回 TaskResponse
```

本次 1.2 交付仓储、查询接口和生命周期 helper。真实扫描路由接入留给 1.3-1.5，预期通过 helper 零改造对接。

---

## 8. 如何保证"未完成任务不会被错误表达为已完成或安全"

### 8.1 查询层面

- `GET /v1/scans/{id}/result` 对非终态任务返回 **409 SCAN_NOT_READY**，不返回任何结果数据
- 前端/调用方不可能拿到一个 queued/running 任务的"空安全结果"

### 8.2 状态流转层面

- 状态守卫强制校验：只有合法流转才能写入
- 终态不可回退：completed/partial_success/failed 进入后锁死

### 8.3 重启恢复层面

- 进程启动时 `recover_interrupted()` 将所有 `running` 和 `queued` 任务标记为 `failed`
- 不会留下"永远 running"或"永远 queued"的僵尸任务
- error 信息区分中断阶段，便于调用方识别

### 8.4 结果语义层面

- `ScanSummary.compute()` 已经确保：任何非全部 completed 的情况都不会产生 `overall_safe=True`
- 这是 1.1 已建立的语义，1.2 不重新实现，直接复用

---

## 9. 要改的模块与不改的模块

### 9.1 新建文件

| 文件 | 说明 |
|------|------|
| `ai-scanner/repositories/__init__.py` | 包初始化 |
| `ai-scanner/repositories/base.py` | `ScanTaskRepository` 协议定义 |
| `ai-scanner/repositories/sqlite.py` | SQLite 实现 |
| `ai-scanner/repositories/helpers.py` | 任务生命周期 helper（create / complete / fail） |
| `ai-scanner/routers/v1_scans.py` | v1 任务查询路由 |
| `ai-scanner/tests/test_repository_sqlite.py` | 仓储层测试 |
| `ai-scanner/tests/test_router_v1_scans.py` | 路由层测试 |

### 9.2 修改文件

| 文件 | 改动 |
|------|------|
| `ai-scanner/main.py` | 注册 v1 路由，启动时初始化仓储和 recover_interrupted |
| `ai-scanner/config.py` | 新增 `DB_PATH` 配置项 |
| `ai-scanner/requirements.txt` | 新增 `aiosqlite` 依赖 |
| `ai-scanner/.env.example` | 新增 `DB_PATH` 配置示例 |

### 9.3 不改的文件

- `models.py` — legacy 模型不动
- `models_v1.py` — 1.1 已定稿，本次直接复用
- `task_store.py` — legacy 内存存储保留给旧路由
- `routers/tasks.py` — legacy 路由不动
- `routers/prompt.py` — legacy 路由不动
- `routers/skills.py` — legacy 路由不动
- `routers/mcp.py` — legacy 路由不动
- `adapters/*` — 适配器不动

---

## 10. 测试计划

### 10.1 仓储层测试 (`tests/test_repository_sqlite.py`)

| 测试 | 说明 |
|------|------|
| `test_save_and_get_task` | 创建后可查 |
| `test_get_nonexistent_returns_none` | scan_id 不存在 → None |
| `test_update_task_status` | 状态更新持久化 |
| `test_start_task_queued_to_running` | start helper 正确转 queued → running 并设 started_at |
| `test_start_task_non_queued_rejected` | 对 running/completed 任务调 start 抛异常 |
| `test_illegal_transition_rejected` | 非法状态流转被拦截（如 completed → running） |
| `test_terminal_state_immutable` | 终态不可变更 |
| `test_save_and_get_result` | 结果写入后可查 |
| `test_get_result_nonexistent` | 无结果 → None |
| `test_list_tasks_ordered` | 按创建时间倒序 |
| `test_list_tasks_limit_offset` | 分页正确 |
| `test_recover_running` | running 任务重启后标记为 failed，error 含 "while running" |
| `test_recover_queued` | queued 任务重启后标记为 failed，error 含 "before execution" |
| `test_recover_does_not_touch_terminal` | 终态任务不受 recover 影响 |
| `test_persistence_across_reconnect` | 关闭连接后重新打开，数据仍在 |

### 10.2 路由层测试 (`tests/test_router_v1_scans.py`)

使用 `httpx.AsyncClient` + FastAPI `TestClient`。

| 测试 | 说明 |
|------|------|
| `test_get_task_success` | 200 + 正确 ScanTask JSON |
| `test_get_task_not_found` | 404 + SCAN_NOT_FOUND |
| `test_get_result_completed` | 终态有结果 → 200 + ScanResult |
| `test_get_result_not_ready` | running → 409 + SCAN_NOT_READY |
| `test_get_result_queued` | queued → 409 + SCAN_NOT_READY |
| `test_get_result_failed_no_result` | failed 但无结果 → 200 + 最小 failed ScanResult |
| `test_get_result_not_found` | scan_id 不存在 → 404 |

### 10.3 重启恢复测试

在仓储层测试中模拟：

1. 创建一个 running 任务和一个 queued 任务
2. 创建一个 completed 任务作为对照
3. 调用 `recover_interrupted()`
4. 断言 running 任务 → failed，error 含 "while running"
5. 断言 queued 任务 → failed，error 含 "before execution"
6. 断言 completed 任务不受影响
7. 断言返回的受影响行数正确

### 10.4 错误分支测试

- 非法 scan_id 格式
- 空数据库查询
- 并发读写（基本烟测）

---

## 11. 实施顺序

1. `requirements.txt` — 新增 `aiosqlite`
2. `.env.example` — 新增 `DB_PATH` 示例
3. `config.py` — 新增 `DB_PATH` 配置项
4. `repositories/base.py` — 协议定义
5. `repositories/sqlite.py` — SQLite 实现（含建表、recover）
6. `repositories/helpers.py` — 生命周期 helper
7. `tests/test_repository_sqlite.py` — 仓储测试，确保存储层可靠
8. `routers/v1_scans.py` — v1 查询路由
9. `tests/test_router_v1_scans.py` — 路由测试
10. `main.py` — 注册 v1 路由，启动时初始化仓储

---

## 12. 依赖

在 `ai-scanner/requirements.txt` 中新增：

```
aiosqlite>=0.20
```

在 `ai-scanner/.env.example` 中新增：

```
# === 数据库配置 ===
# DB_PATH=data/scans.db
```

无其他新外部依赖。

---

## 13. 验证方式

```bash
cd ai-scanner && python -m pytest tests/test_repository_sqlite.py tests/test_router_v1_scans.py -v
```

全部通过即视为 1.2 可收口。
