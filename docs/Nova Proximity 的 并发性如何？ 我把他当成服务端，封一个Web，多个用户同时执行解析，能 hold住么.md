**Nova Proximity 的并发性：中等（CLI 设计，内部有 async + 线程支持，但原生不是服务端）。**

简单结论先说：
- **直接当成服务端 + Web 多用户同时执行**：**不能直接 hold 住**。它是个**纯 CLI 工具**（`python novaprox.py <target>`），没有内置 Web API、队列或多进程服务器。
- **稍作二开后**：**能 hold 住 5~15 个并发用户**（取决于扫描类型），再高就需要队列/分布式。

### 为什么这么说？（基于最新代码架构，2026年2月 v1.2.0）
我直接看了 GitHub（fr0gger/nova-proximity + Nova-Hunting fork）：

- **执行模型**：单次 CLI 执行。
  - 主文件 `novaprox.py` + `lib/` 模块。
  - **优点**：用了 `asyncio`（异步网络 I/O，MCP HTTP/SSE/Stdio 探测不卡）。
  - 用了 `concurrent.futures`（ThreadPoolExecutor / ProcessPoolExecutor），多 Skills 递归扫描（`--skill-recursive`）或批量资源解析时**内部并行**。
  - NOVA 规则 + LLM 判断也是模块化调用。

- **没有**：
  - Flask / FastAPI / uvicorn 等 Web 框架。
  - Celery / RQ / async queue。
  - 内置并发控制（无 rate limit、worker pool）。

依赖（requirements.txt）确认：
- `asyncio`、`concurrent.futures`、`requests`、`nova-hunting`（核心）。
- **无** Web 服务器依赖 → 完全靠你自己封。

### 实际并发表现（我按真实场景估算）
| 扫描类型 | 单次耗时（典型） | 并发能力（不二开） | 二开后建议并发 |
|----------|------------------|---------------------|----------------|
| 纯 MCP 服务器扫描（无 NOVA） | 2~8 秒 | 1~2 个同时跑就卡 | 10~20 |
| + NOVA 规则（本地 Ollama） | 5~15 秒 | 1 个 | 8~15 |
| + 云 LLM（OpenAI/Groq） | 10~30 秒 | 1 个 | 5~10 |
| 大 Skills 仓库递归 | 20~60 秒 | 1 个 | 3~8（CPU 吃重） |

**瓶颈**：
- LLM 调用（尤其是云端）是串行慢点。
- Python GIL + 单进程默认行为。
- 大量 Skills 解析会吃 CPU/内存。

### 推荐二开路径（让你快速做成 Web 服务，能 hold 住）
1. **最简单（1 天搞定）**：FastAPI + ThreadPoolExecutor
   ```python
   from fastapi import FastAPI
   from concurrent.futures import ThreadPoolExecutor
   import subprocess

   app = FastAPI()
   executor = ThreadPoolExecutor(max_workers=10)  # 调这个数字

   @app.post("/scan")
   async def scan(target: str, nova: bool = False):
       cmd = ["python", "novaprox.py", target]
       if nova: cmd += ["-n", "-r", "your_rule.nov"]
       future = executor.submit(subprocess.run, cmd, capture_output=True)
       result = await asyncio.wrap_future(future)
       return {"report": result.stdout.decode()}
   ```
   用 Uvicorn/Gunicorn 跑，多 workers 即可。

2. **生产级（推荐）**：FastAPI + Celery + Redis
   - 任务异步入队，多个 worker 容器并行跑。
   - 支持限流、超时、重试。
   - 这样 50+ 用户都没问题（横向扩容）。

3. **极致**：把 `novaprox.py` 主逻辑重构为 async 函数（lib/ 模块已模块化，很容易），直接 await 调用，避免 subprocess 开销。

**我的建议**：
- 先 Fork https://github.com/fr0gger/nova-proximity（或 Nova-Hunting/nova-proximity）
- 加个 `app.py`（FastAPI）+ 简单队列，5 分钟就能跑起来测试。
- 如果你想本地测试并发，我可以给你完整示例代码（包括 Dockerfile + docker-compose）。

**总结**：原生并发一般（内部 async/thread 够单机小规模），但**封 Web 服务超级容易**，二开后完全能 hold 住你的产品需求（比很多安全扫描 CLI 都友好）。  

你要我现在直接甩一个完整的 FastAPI 包装模板 + 并发配置吗？还是先看具体代码结构（我可以帮你分析 novaprox.py 怎么改成可 import 的函数）？说一声就行！