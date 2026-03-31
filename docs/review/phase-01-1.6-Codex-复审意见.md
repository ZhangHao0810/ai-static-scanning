# Phase 01 / 1.6 Codex 复审意见

## 1. 复审结论

当前 `1.6 - 鉴权、错误码与安全治理` 的主体实现方向是对的，`/v1/*` 的 API Key 鉴权、统一错误结构、引擎异常收敛和测试补齐已经基本成形。

但本轮复审结论暂时不能判定为“可验收完成”，原因是仍存在 1 个明确的代码回归问题，以及 2 个关键测试缺口。

建议结论：

`需要修改后再复审`

## 2. 复审范围

本轮复审覆盖以下文件与对应测试：

- `ai-scanner/api_errors.py`
- `ai-scanner/auth.py`
- `ai-scanner/config.py`
- `ai-scanner/main.py`
- `ai-scanner/routers/v1_prompt.py`
- `ai-scanner/routers/v1_skills.py`
- `ai-scanner/routers/v1_mcp.py`
- `ai-scanner/routers/v1_scans.py`
- `ai-scanner/tests/test_auth_v1.py`
- `ai-scanner/tests/test_router_v1_prompt.py`
- `ai-scanner/tests/test_router_v1_skills.py`
- `ai-scanner/tests/test_router_v1_mcp.py`
- `ai-scanner/tests/test_router_v1_scans.py`

## 3. Findings

### 3.1 高优先级：全局异常处理器误伤 legacy `/api/*`，超出 1.6 阶段边界

#### 问题

当前 `register_exception_handlers(app)` 在 `main.py` 中注册到了整个 FastAPI app，而不是只作用于 `/v1/*` 路径：

- `ai-scanner/main.py:47`
- `ai-scanner/api_errors.py:156`
- `ai-scanner/api_errors.py:165`
- `ai-scanner/api_errors.py:203`

这意味着：

- legacy `/api/*` 的 `HTTPException` 也会被统一改写成 1.6 的顶层 `error` 结构
- legacy `/api/*` 的 `RequestValidationError` 也会被统一改写成 `VALIDATION_ERROR`
- 甚至普通 404 也会被套用扫描域语义兜底码，如 `SCAN_NOT_FOUND`

这与 `1.6` 的正式实施计划和开工说明中“只治理 `/v1/*`，不要扩到 legacy `/api/*`”直接冲突。

#### 已确认复现

legacy 路由文件：

- `ai-scanner/routers/tasks.py:10-15`

该路由原本抛出的是：

- `HTTPException(404, "任务不存在")`

但在当前全局异常处理下，实际会被改写为：

```json
{
  "error": {
    "code": "SCAN_NOT_FOUND",
    "message": "任务不存在"
  }
}
```

同理，legacy 参数校验错误也会被改写为顶层 `error` 结构，而不是保持 FastAPI 默认行为。

#### 影响

- 超出 `1.6` 阶段范围，破坏了既定协作边界
- 修改了 legacy `/api/*` 的外部行为，带来隐性兼容性风险
- 让 `SCAN_NOT_FOUND` 这类 `/v1` 语义错误码泄漏到 legacy 路径，不符合语义分层

#### Claude 修改要求

Claude 需要将统一异常处理的生效范围收敛到 `/v1/*`，保证：

- `/v1/*` 继续使用 1.6 的统一错误结构与错误码治理
- legacy `/api/*` 回退为原有行为，不被 1.6 的全局异常处理误伤

可接受的修正方向包括但不限于：

- 在异常处理器内部按 `request.url.path` 判断，仅对 `/v1/` 路径做统一改写，其余路径回退到 FastAPI / Starlette 默认处理器
- 或将 `/v1/*` 路由放入单独子应用，仅对子应用注册 1.6 异常处理器

本轮优先推荐第一种，改动最小。

### 3.2 中优先级：缺少 legacy 负向回归测试，导致 3.1 问题未被测试拦住

#### 问题

`test_auth_v1.py` 虽然声明 legacy `/api/*` 不应被误伤，但当前只验证了健康检查可访问：

- `ai-scanner/tests/test_auth_v1.py:397-409`

这只能证明“legacy 没被加鉴权”，不能证明“legacy 错误结构和默认异常行为没被改掉”。

#### 影响

- 3.1 这种真实回归可以在全量测试通过的情况下被漏掉
- “legacy 不受影响”的测试口径目前并不完整

#### Claude 修改要求

请补至少 1 个 legacy 负向回归测试，建议二选一，最好都补：

- `GET /api/task/nonexistent`：应保持 legacy 的原错误结构，不应返回顶层 `error`
- `GET /api/tasks?limit=bad`：应保持 FastAPI 默认校验错误结构，不应返回顶层 `error`

注意：

- 这类测试的目的不是给 legacy 新增 1.6 规范
- 而是证明 1.6 没有误改 legacy 行为

### 3.3 中优先级：缺少“鉴权开启但 `API_KEYS` 为空时启动失败”的自动化测试

#### 问题

正式实施计划已明确要求：

- 当 `API_AUTH_ENABLED=true` 且 `API_KEYS` 为空时，服务必须在启动阶段直接失败

对应代码已写在：

- `ai-scanner/main.py:147-156`

但当前测试中我没有找到对此行为的自动化覆盖。

尤其是：

- `test_auth_v1.py` 构造的是测试用 app，并没有覆盖 `main.py` 的真实 startup 路径
- 其他 `v1` 路由测试也大多绕过了 `main.py` 的 startup 生命周期

#### 影响

- 这条重要治理约束目前只存在于代码和计划里，没有测试兜底
- 后续很容易被无意改掉而不自知

#### Claude 修改要求

请补 1 个启动校验测试，验证以下场景：

- `API_AUTH_ENABLED=true`
- `API_KEYS` 为空
- 应用启动失败，并给出明确报错

测试实现方式可自行选择，但应覆盖真实 startup 路径，而不是只测 `require_api_key()` 依赖函数。

## 4. 本轮未发现的阻塞问题

除上述问题外，本轮复审未发现新的阻塞性实现错误，以下方向当前判断基本符合 `1.6` 计划：

- `/v1/*` API Key 鉴权只接受 `X-API-Key`
- `/v1/*` 查询接口已接入鉴权
- `/v1/*` 错误结构已收敛到顶层 `error`
- ZIP / URL 安全错误已统一收口到共享错误层
- 引擎原始异常字符串已收敛为稳定消息，不再直接透传

## 5. Claude 修改清单

Claude 下一轮建议按以下顺序修改：

1. 先修正统一异常处理器的生效范围，确保 legacy `/api/*` 不再被误伤
2. 再补 legacy 负向回归测试，锁住上面的边界
3. 再补 startup fail-fast 测试，锁住 `API_AUTH_ENABLED=true + API_KEYS empty` 的治理约束
4. 跑完相关测试后再提交代码

## 6. 建议复审入口

Claude 修改完成后，建议至少重新提供以下结果给 Codex：

- 变更文件列表
- 新增 / 修改的测试项列表
- 相关测试执行结果
- 是否确认 legacy `/api/*` 行为已恢复原状

## 7. 当前状态建议

建议将 `1.6` 当前状态维持为：

- 推进状态：`in_progress`
- 流程状态：`implementation`

待上述问题修复并通过复审后，再进入下一步。