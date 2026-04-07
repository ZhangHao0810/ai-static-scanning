# MCP 远端扫描测试样例

本目录提供一个最小可用的远端 MCP 测试服务，方便用 `ai-scanner` 的 `/v1/scans/mcp` 做联调。

## 文件

- `demo_remote_mcp_server.py`：可直接启动的 MCP 测试服务

## 1. 在 Linux 上启动这个 MCP 服务

```bash
cd testdata/mcp
python3 -m venv .venv-mcp
source .venv-mcp/bin/activate
pip install "mcp[cli]" "uvicorn>=0.30,<1.0" "starlette>=0.37,<1.0"
python demo_remote_mcp_server.py --host 0.0.0.0 --port 8765
```

启动后：

- 健康检查：`http://127.0.0.1:8765/healthz`
- MCP 地址：`http://127.0.0.1:8765/mcp`

## 2. 先验证 MCP 服务自己是通的

```bash
curl http://127.0.0.1:8765/healthz
```

预期返回：

```json
{"status":"ok","service":"ai-scanner-demo-mcp","mcp_endpoint":"/mcp"}
```

## 3. 用 Postman / curl 调 ai-scanner 的 MCP 扫描接口

请把下面请求中的 `server_url` 换成 MCP 服务可访问地址。

如果 `ai-scanner` 和这个 MCP 服务在同一台机器上，通常可用：

`http://127.0.0.1:8765/mcp`

如果 Postman 在另一台机器上，而 ai-scanner 部署在 Linux 上，仍然要以 **ai-scanner 所在机器视角** 填可达地址。

示例请求：

```bash
curl -X POST http://127.0.0.1:8077/v1/scans/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "target_mode": "remote",
    "server_url": "http://127.0.0.1:8765/mcp",
    "async": true,
    "engines": ["mcp_scanner"]
  }'
```

说明：

- 当前 `mcp` 扫描按项目现状只支持 `target_mode=remote`
- 当前接口通常是异步模式，先返回 `scan_id`
- 拿到 `scan_id` 后，再查结果：

```bash
curl http://127.0.0.1:8077/v1/scans/<scan_id>/result
```

## 4. Postman 建议

- Method: `POST`
- URL: `http://<ai-scanner-ip>:8077/v1/scans/mcp`
- Header:
  - `Content-Type: application/json`
- Body:

```json
{
  "target_mode": "remote",
  "server_url": "http://<mcp-server-ip>:8765/mcp",
  "async": true,
  "engines": ["mcp_scanner"]
}
```

## 5. 预期结果

如果链路正常，结果里通常应能看到：

- 扫描任务创建成功
- 最终状态进入 `completed` 或扫描器定义的终态
- 扫描器能识别这是一个远端 MCP 服务
- 工具、资源、提示等对象被枚举或分析

如果失败，优先检查：

1. `server_url` 是否从 ai-scanner 所在机器可达
2. 8765 端口是否放通
3. MCP 服务是否仍在运行
4. `ai-scanner` 的 `/v1/scans/mcp` 当前是否要求额外鉴权参数
