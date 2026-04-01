# Phase 01 / 1.9 Codex 复审意见

## 1. 复审结论
本轮 `1.9 - MCP Remote 鉴权支持` 复审通过。

此前复审提出的两个问题已完成修复：
- adapter 向底层 `mcp-scanner` 透传的参数名已从 `headers` 修正为 `http_headers`
- `custom_headers` 覆盖受保护头的问题已在路由层显式拦截

当前未发现新的阻塞问题，可以将 `1.9` 视为代码实施完成，进入文档回填与收口阶段。

## 2. 复审确认点

### 2.1 adapter -> 底层 SDK 契约已补实
- 文件：`ai-scanner/adapters/cisco_mcp_scanner.py`
- 当前 `scan_remote_server_tools` / `scan_remote_server_prompts` / `scan_remote_server_resources` 均已使用 `http_headers`
- 新增 `ai-scanner/tests/test_adapter_cisco_mcp.py` 对该契约做了专项覆盖，并显式断言：
  - 传入的是 `http_headers`
  - 不再传 `headers`

这解决了此前“API 层虽有 remote_auth，但真实 SDK 调用未必生效”的阻塞问题。

### 2.2 custom_headers 受保护头覆盖已被拦截
- 文件：`ai-scanner/routers/v1_mcp.py`
- 当前已在路由层对以下受保护头做冲突检查：
  - `Authorization`
  - `api_key_header` 指定的 header 名
- 冲突时直接返回 `INVALID_FIELD_VALUE`
- `tests/test_router_v1_mcp.py` 已补 6 个对应测试，覆盖大小写变体与正例

这与 `1.9` 文档中“不允许调用方覆盖基础请求头策略”的边界一致。

### 2.3 之前已确认的正确点仍成立
- `remote_auth` 结构化建模方向正确
- `nova` 不消费远程鉴权参数
- `request_meta` 保持脱敏摘要，不写入 token / api_key / custom_headers value
- 结果接口未发现敏感值回显路径

## 3. 本轮未发现的新问题
本轮复审未发现新的阻塞问题。

## 4. 残留风险 / 技术债
以下项仍建议记录，但不阻塞 `1.9` 关闭：

### 4.1 当前只通过 `http_headers` 透传，未使用底层 SDK 的 `auth=` 结构化参数
- 当前实现路线与 `1.9` 范围一致，已满足“无交互显式鉴权”目标
- 但如果后续需要：
  - token refresh
  - 更复杂的结构化 auth 能力
  - 与底层 SDK 的深度认证语义对齐
  可能仍需进一步适配 `auth=` 参数

这属于后续增强项，不属于本轮阻塞问题。

### 4.2 既有非阻塞技术债仍在
- `on_event("startup")` 废弃告警仍存在
- 这与 `1.9` 无关，可继续沿用现有技术债记录

## 5. 复审建议
建议下一步由 Codex：
1. 更新 `1.9` 子阶段状态与 Phase 1 收口状态
2. 回填交付文档中的 MCP Remote 鉴权调用示例
3. 评估是否在 `Phase 1` 完成后正式关闭本阶段，进入 `Phase 2`