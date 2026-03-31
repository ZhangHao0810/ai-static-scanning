# Phase 01 / 1.8 Codex 复审意见

## 1. 复审结论

本轮针对 `1.8 - legacy 接口下线与移除` 的修正复审已完成，当前结论为：`复审通过`。

本次复审确认：
- legacy `/api/*` 已从真实运行时入口 `main.app` 中移除
- legacy 下线测试已改为直接锁定真实 `main.app` 的路由注册结果与请求级 404 行为
- `/v1/*` 主线路由仍保留，`models.py` 等共享基础设施未被误删
- `auth.py`、`tests/conftest.py` 中与 legacy 状态相关的过时措辞已同步修正

## 2. 本轮复审范围

本轮复审覆盖以下实现与修正内容：
- `ai-scanner/main.py`
- `ai-scanner/routers/health.py`（删除）
- `ai-scanner/routers/tasks.py`（删除）
- `ai-scanner/routers/prompt.py`（删除）
- `ai-scanner/routers/skills.py`（删除）
- `ai-scanner/routers/mcp.py`（删除）
- `ai-scanner/task_store.py`（删除）
- `ai-scanner/tests/test_auth_v1.py`
- `ai-scanner/tests/test_legacy_routes_removed.py`
- `ai-scanner/auth.py`
- `ai-scanner/tests/conftest.py`

对应 code commit：
- `2959c95` `feat(phase-1.8): legacy /api/* 路由下线与移除`
- `04d8ee9` `test(phase-1.8): 改为验证真实 main.app 的路由注册结果`

## 3. 复审结果

### 3.1 已锁定真实运行时入口

`tests/test_legacy_routes_removed.py` 已不再使用手工拼装的测试 app，而是直接基于真实 `main.app` 做两类验证：
- 路由注册检查：遍历 `main.app.router.routes`，断言不存在任何 `/api/*` 路径
- 请求级 404 检查：直接对真实 `main.app` 发请求，确认所有历史 legacy 端点均返回 `404`

这解决了上一轮复审中的核心问题，也真正为 `main.py` 的运行时注册结果建立了防回归保护。

### 3.2 1.8 计划范围已达成

结合本轮代码与测试结果，`1.8` 正式计划中的核心交付物已完成：
- `main.py` 不再注册 legacy router
- legacy 路由文件与 `task_store.py` 已删除
- 自动化测试已从“legacy 不误伤”切换为“legacy 已下线”验证口径
- `/v1/*` 主线能力与共享模型未被误伤

### 3.3 文案与口径已同步

上一轮复审中提到的两个非阻塞一致性项也已修正：
- `ai-scanner/auth.py` 已更新为“legacy `/api/*` 已于 Phase 1.8 完全下线”
- `ai-scanner/tests/conftest.py` 已更新为“legacy 已下线验证样本”

当前代码、测试与文档口径已经一致。

## 4. 验证记录

本轮复审补做了目标测试复核：
- `pytest ai-scanner/tests/test_legacy_routes_removed.py -q` -> `11 passed, 3 warnings`

同时结合 Claude 的交付汇报：
- `pytest tests/` -> `306 passed, 3 warnings`

说明当前 legacy 下线验证与主回归口径均已通过。

## 5. 残留风险与非阻塞项

以下仍为非阻塞技术债，不影响 `1.8` 通过：
- `main.py` 中 `@app.on_event("startup")` 仍有废弃告警，后续可迁移到 lifespan
- `tests/test_legacy_routes_removed.py` 中 `asyncio.get_event_loop()` 仍有废弃告警，后续可迁移到 `asyncio.run()` 或等价写法

这些问题属于后续基础设施整理，不构成当前 `1.8` 的阻塞项。

## 6. 当前状态建议

建议当前 `1.8` 状态更新为：
- 推进状态：`done`
- 流程状态：`reviewed`

同时建议 `Phase 1 - 统一 API 基础能力` 整体收口为完成态，并由 Codex 在下一轮启动 `Phase 2` 的阶段规划。
