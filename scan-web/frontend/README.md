# AI 安全扫描平台 — 前端

基于 **Vue 3 + Vite + Element Plus** 构建的 Web 前端，为 AI 安全静态扫描平台提供可视化操作界面。

## 技术栈

| 依赖 | 版本 | 用途 |
|------|------|------|
| Vue 3 | ^3.5 | 前端框架（Composition API + `<script setup>`） |
| Vite | ^8.0 | 构建工具 / 开发服务器 |
| Element Plus | ^2.13 | UI 组件库 |
| @element-plus/icons-vue | ^2.3 | 图标库 |
| Axios | ^1.13 | HTTP 请求（与后端 FastAPI 通信） |

## 目录结构

```
frontend/
├── src/
│   ├── api/
│   │   └── scan.js          # 封装后端 API 调用（提交扫描、查询任务）
│   ├── components/
│   │   ├── ScanPanel.vue    # 扫描控制面板（类型选择、文件上传/粘贴、LLM 开关）
│   │   ├── ReportView.vue   # 扫描报告展示（Prompt/Skills/MCP 三种报告格式）
│   │   └── HistoryPanel.vue # 历史任务列表
│   ├── App.vue              # 根组件
│   └── main.js              # 入口
├── index.html
├── vite.config.js
└── package.json
```

## 核心功能

### ScanPanel — 扫描面板

- **三种扫描类型**：Prompt / Skills / MCP（单选切换）
- **Prompt 模式**：
  - Tab 1：上传 `.txt` 文件
  - Tab 2：直接在文本框粘贴内容，支持字符计数
- **Skills / MCP 模式**：上传 ZIP 压缩包
- **LLM 增强开关**：启用后调用 NOVA 语义规则引擎（需后端配置 API Key）
- **Prompt 扫描**：同步返回结果，无需轮询
- **Skills / MCP 扫描**：异步任务，每 2 秒轮询一次状态

### ReportView — 报告视图

- **Prompt 报告**：整体风险等级徽章（HIGH / MEDIUM / LOW / SAFE）、正则 findings 折叠列表（含规则 ID、严重度、匹配片段、上下文、修复建议）、NOVA 语义分析结果（启用 LLM 时）
- **Skills / MCP 报告**：NOVA 分析 findings、安全标记表、工具列表、Prompt 列表

### HistoryPanel — 历史记录

展示本次会话内的所有扫描任务及状态（pending / running / completed / failed），点击可重新查看报告。

## 快速启动

```bash
# 安装依赖
npm install

# 开发模式（热更新，默认 http://localhost:3000）
npm run dev

# 生产构建
npm run build
```

> 前端默认将 API 请求代理到 `http://localhost:8000`（后端 FastAPI），
> 代理配置见 `vite.config.js`。

## 与后端通信

所有请求封装在 `src/api/scan.js`：

| 函数 | 方法 | 端点 | 说明 |
|------|------|------|------|
| `submitScan(type, file, useLlm)` | POST | `/api/scan/{type}` | 上传文件提交扫描 |
| `submitPromptText(text, useLlm)` | POST | `/api/scan/prompt-text` | 粘贴文本提交扫描 |
| `getTask(taskId)` | GET | `/api/task/{id}` | 查询任务状态及结果 |
| `listTasks()` | GET | `/api/tasks` | 获取所有历史任务 |
