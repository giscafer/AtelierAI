# SSE 改造评估：SSE + @microsoft/fetch-event-source

> 本文档评估将 Atelier AI（ai-fashion-house）实时通信从 **WebSocket** 迁移至 **SSE（Server-Sent Events）+ [@microsoft/fetch-event-source](https://github.com/Azure/fetch-event-source)** 的可行性、目标架构、API 协议规范（RFC）与迁移路线。
>
> **当前状态：** 已迁移至 **SSE + REST Job 模式**；`/api/ws` WebSocket 已移除。
>
> **文档版本：** v1.1 · 最后评审：2026-06-28（对照当前 `dev` 分支：`fabric_weaver` 命名、`DesignStudio` / `PanoramaWeaver` 路由、作品库 REST）

相关文档：[GCP 成本分析](GCP_COST_ANALYSIS.md) · [DEPLOY.md](../DEPLOY.md) · [README.md](../README.md)

---

## 1. 摘要与建议

### 1.1 结论

| 问题 | 建议 |
|------|------|
| 是否推荐迁移？ | **有条件推荐** — 若目标是标准化 HTTP、改进任务取消、支持多作业并行，而非为了省 GCP 费用 |
| 推荐架构？ | **Job 模式**：`POST` 启动作业 → 返回 `job_id` → `fetchEventSource` 订阅 SSE 流 |
| 是否用一条全局 SSE 长连接替代 WS？ | **不推荐** — SSE 单向；上行（prompt / 图片）走 REST，下行（Agent 事件）走 SSE |
| 「代理协作实时 UI」SSE 能否做到？ | **能** — 见 [§2.6](#26-sse-能否覆盖代理协作实时-ui) |
| 迁移阻塞项？ | **Session affinity / Job 同实例** — `POST` 与 `GET .../events` 不能落到不同 Cloud Run 实例 |
| 迁移非阻塞项？ | Artifact Signed URL、multipart 上传 — Phase 5，不挡协议切换 |

### 1.2 一句话对比

- **WebSocket（现状）：** 一条持久全双工连接，客户端 `sendJsonMessage`，服务端 `send_json`，全局 `WebSocketProvider`。
- **SSE（目标）：** 每次工作流 = 一次 REST 提交 + 一条短生命周期 SSE 流；无全局「已连接」概念，改为 health check + per-job streaming。

### 1.3 WebSocket 必要性评审（对照当前代码）

| 现状 WS 用法 | 是否「非 WS 不可」 | 说明 |
|-------------|-------------------|------|
| ADK 流式事件（log / function_call / text / artifact / state） | **否** | 纯服务端 → 客户端推送，SSE 等价 |
| 各页一次性提交（prompt、Base64 图片、video 参数） | **否** | REST `POST` 更合适 |
| Panorama Weaver 两阶段（出图 → 视频） | **否** | 两次顺序操作，两次 `POST + SSE` + `session_id` |
| 全局 `readyState` 门禁 | **否** | `GET /api/` health 更标准 |
| Cloud Run 多实例 + 内存 Job queue | **短期是 WS 优势** | 长连接 + session-affinity 更省心 |
| 流式输出中途再发 follow-up prompt | **理论 WS 优势** | 后端 `while True` 支持，**Design Studio UI 未使用** |

**结论：** 保留 WS 的主因是**已上线架构 + 部署亲和**，不是 SSE 无法复制用户体验。

---

## 2. 现状：WebSocket 架构

### 2.1 连接与依赖

| 项 | 说明 |
|----|------|
| 后端 | [`src/ai_fashion_house/web/api.py`](../src/ai_fashion_house/web/api.py) — `@api.websocket("/ws")` + REST `/library` |
| 前端 | [`ui/src/contexts/WebSocketContext/index.jsx`](../ui/src/contexts/WebSocketContext/index.jsx) |
| 全局事件路由 | [`ui/src/App.jsx`](../ui/src/App.jsx) — Design Studio 相关 WS 事件写入 React Query |
| Agent 包 | [`fabric_weaver_agent`](../src/ai_fashion_house/agents/fabric_weaver_agent/)（Panorama Weaver 流水线） |
| npm | `react-use-websocket` ^4.13.0 |
| URL | `VITE_WS_URL` 或动态 `wss://<host>/api/ws`（[`WebSocketContext`](../ui/src/contexts/WebSocketContext/index.jsx)，**非**硬编码 localhost） |
| 消息大小 | `WS_MAX_SIZE` 默认 32MB（[`cli.py`](../src/ai_fashion_house/cli.py)） |
| 日志 | WS 入站 payload 经 `_summarize_ws_payload` 脱敏/截断 Base64（[`api.py`](../src/ai_fashion_house/web/api.py)） |

所有页面共享 **同一条** WebSocket（`share: true`）。侧边栏用 `ReadyState.OPEN` 显示连接状态（[`ui/src/layouts/Default/index.jsx`](../ui/src/layouts/Default/index.jsx)）。

### 2.2 路由与页面

| 路由 | 页面 | WS 用途 |
|------|------|---------|
| `/design-studio` | `DesignStudioPage` | `start_design` + ADK 流式事件 |
| `/panorama-weaver` | `PanoramaWeaverPage` | Fabric Weaver 出图 / 视频 |
| `/garment-three-view` | `GarmentThreeViewPage` | 三视图生成 |
| `/library` | `LibraryPage` | 列表 REST；视频生成 WS |
| `/` | `LandingPage` | 无 WS |
| `/about` | `ProjectOverviewPage` | 无 WS |

### 2.3 客户端 → 服务端事件

常量定义：[`constants/workflows.py`](../src/ai_fashion_house/constants/workflows.py)、[`ui/src/constants/workflows.js`](../ui/src/constants/workflows.js)。  
后端 **同时接受 canonical 与 legacy 事件名**。

| Canonical `event` | Legacy `event` | 页面 | `data` 要点 |
|-------------------|----------------|------|------------|
| `start_fabric_weaver` | `start_lace_visual` | PanoramaWeaver | `images[]`、`session_id`、`extra_constraints`、`include_grid` |
| `fabric_weaver_video` | `lace_visual_video` | PanoramaWeaver | `session_id`、`selected_image`、`scene_description` |
| `start_design` | — | DesignStudio | `prompt`；可选 `user_id`、`session_id` |
| `start_garment_three_view` | — | GarmentThreeView | `images[]`、`session_id`、`aspect_ratio` |
| `library_generate_video` | — | LibraryPage | `item_id`、`scene_description` |

### 2.4 服务端 → 客户端事件

| Canonical `event` | Legacy `event` | 用途 |
|-------------------|----------------|------|
| `log` | — | 进度 / 连接确认 |
| `error` | — | 错误（string 或 `{ workflow, message, ... }`） |
| `function_call` | — | ADK 工具调用 |
| `function_response` | — | ADK 工具返回 |
| `text_response` | — | Agent 文本片段 |
| `artifact` | — | Base64 图片、CSV 等 |
| `state` | — | ADK session state |
| `fabric_weaver_images_complete` | `lace_visual_images_complete` | Fabric Weaver 出图结束 |
| `fabric_weaver_video_complete` | `lace_visual_video_complete` | Fabric Weaver 视频结束 |
| `garment_three_view_complete` | — | 三视图结束 |
| `library_video_complete` | — | 作品库视频结束 |

**`data.workflow`：** 新事件为 `fabric_weaver`；作品库历史条目可能仍为 `lace_visual`（legacy metadata，见 [`library.py`](../src/ai_fashion_house/utils/library.py)）。

Artifact 经 WebSocket 以 Base64 内联推送（`send_artifacts`）；Design Studio artifact 含 `section_key`（`designInspirations` / `fashionImage`）。作品库 CRUD 已走 REST（`/api/library`）。

### 2.5 时序（现状）

```mermaid
sequenceDiagram
    participant UI as React_UI
    participant WS as WebSocket_api_ws
    participant ADK as InMemoryRunner

    UI->>WS: connect persistent
    WS-->>UI: log connection established
    UI->>WS: sendJsonMessage event plus data
    WS->>ADK: run workflow
    loop streaming
        ADK-->>WS: ADKEvent
        WS-->>UI: JSON event plus data
    end
    UI->>WS: next sendJsonMessage
```

### 2.6 SSE 能否覆盖「代理协作实时 UI」

产品侧「AI 代理持续协作、界面实时更新」主要指：

1. **服务端持续推送** — `function_call`、`text_response`、`artifact`、`log` 等随执行逐步到达 UI。
2. **用户触发一次任务** — 点击开始或上传图片后，等待流式结果。

这两类需求 **SSE 完全满足**。UI handler 从 `lastJsonMessage` 改为 `onEvent(event, data)` 即可，事件语义不变。

### 2.7 全局 WS 的已知问题（迁移收益）

| 问题 | 现状 | SSE Job 模式 |
|------|------|-------------|
| `lastJsonMessage` 单槽 | 全站共用最后一条消息 | 每 job 独立 callback |
| 多 Tab 并行 | 事件可能串页 | 每 job 独立 `AbortController` |
| 取消 Veo 长任务 | `close()` 整连接 | `AbortController.abort()` |
| 大图 Base64 走 WS | 32MB JSON 帧 | REST POST（后续 multipart） |
| WS OPEN ≠ API 健康 | 侧边栏 Wifi 只看 WS | `GET /api/` |

[`App.jsx`](../ui/src/App.jsx) 按 `workflow` 过滤，避免 Fabric Weaver / 三视图 / 库视频事件污染 Design Studio 的 React Query。迁移时将该逻辑迁入 Design Studio 的 `onEvent` 或 Context，**勿**再依赖全局 `lastJsonMessage`。

### 2.8 README 与文档表述

[`README.md`](../README.md) 写「需要全双工」。**更准确：** 当前是「一次上行 + 长时间下行流」；WS 把两者绑在同连接上是实现选择。Panorama Weaver 两阶段是**顺序**两次提交，非同时双向。迁移后建议在 README / DEPLOY 同步为 SSE + REST 表述。

---

## 3. 目标架构：Job + SSE + fetch-event-source

### 3.1 设计原则

1. **上行：** REST `POST`（JSON；Phase 5 可 multipart）
2. **下行：** SSE `text/event-stream`
3. **一次工作流 = 一个 job_id = 一条 SSE 流**
4. **事件 `data`** 与现 WS **结构相同**；SSE `event:` 行对应 WS `event` 字段
5. **新 REST 路径** 用 `fabric-weaver`；可选保留 `lace-visual` 别名（兼容旧客户端）

### 3.2 时序（目标）

```mermaid
sequenceDiagram
    participant UI as React_UI
    participant API as FastAPI_REST
    participant SSE as SSE_stream
    participant ADK as InMemoryRunner

    UI->>API: POST /api/workflows/start-design
    API-->>UI: 202 job_id stream_url
    UI->>SSE: fetchEventSource stream_url
    API->>ADK: run workflow
    loop until done or error
        ADK-->>SSE: emit events
        SSE-->>UI: onmessage
    end
    SSE-->>UI: event done
    UI->>UI: abortController.abort
```

### 3.3 为何使用 @microsoft/fetch-event-source

| 能力 | 原生 `EventSource` | `@microsoft/fetch-event-source` |
|------|-------------------|--------------------------------|
| HTTP 方法 | 仅 GET | 支持 POST（若单请求启流） |
| 自定义 Headers | 否 | 是（Auth、`Accept`） |
| 取消长任务 | 需关闭连接 | **`AbortController.signal`** |
| 重试策略 | 浏览器默认 | 可配置 `onerror` |
| React 集成 | 需自行封装 | Promise + 回调 |

**v1 推荐：** `POST` 创建 job → `GET /api/jobs/{id}/events` 订阅（method GET）。fetch-event-source 统一取消与错误处理。

---

## 4. API / 事件协议 RFC

以下为建议的 **v1 协议**。Phase 1 起可与 `/ws` 并行。

### 4.1 通用约定

- **Base path：** `/api`（FastAPI `root_path`）
- **Content-Type（POST）：** `application/json`
- **Content-Type（SSE）：** `text/event-stream; charset=utf-8`
- **认证（未来）：** `Authorization: Bearer <token>`；v1 无鉴权
- **错误响应（POST）：** HTTP 4xx/5xx + `{ "detail": "..." }`
- **`stream_url`：** 相对路径；前端拼接 origin 或使用统一 API base
- **Session affinity：** SSE 请求带 `credentials: 'include'`

### 4.2 启动作业 — REST Endpoints

#### POST `/api/workflows/start-design`

Design Studio（`marketing_agent` + ADK）。

**Request body:**

```json
{
  "prompt": "string, required",
  "user_id": "string, optional",
  "session_id": "string, optional"
}
```

**Response `202 Accepted`:**

```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "stream_url": "/api/jobs/550e8400-e29b-41d4-a716-446655440000/events",
  "workflow": "start_design"
}
```

---

#### POST `/api/workflows/fabric-weaver/images`

Panorama Weaver 面料分析 + 成衣出图。  
**别名（可选）：** `POST /api/workflows/lace-visual/images`

**Request body:**

```json
{
  "images": [
    { "data": "<base64>", "mime_type": "image/jpeg" }
  ],
  "session_id": "string, optional",
  "extra_constraints": "string, optional",
  "include_grid": true
}
```

**Response:** 同 4.2，`workflow`: `"fabric_weaver"`，`phase`: `"images"`

---

#### POST `/api/workflows/fabric-weaver/video`

Panorama Weaver 场景视频。  
**别名（可选）：** `POST /api/workflows/lace-visual/video`

**Request body:**

```json
{
  "session_id": "string, required",
  "selected_image": 1,
  "scene_description": "string, optional"
}
```

---

#### POST `/api/workflows/garment-three-view`

**Request body:**

```json
{
  "images": [{ "data": "<base64>", "mime_type": "image/jpeg" }],
  "session_id": "string, optional",
  "aspect_ratio": "string, optional"
}
```

---

#### POST `/api/workflows/library/video`

**Request body:**

```json
{
  "item_id": "string, required",
  "scene_description": "string, optional"
}
```

---

#### GET `/api/`（已有）

```json
{ "message": "Atelier AI API is running!" }
```

替代 WebSocket「连接就绪」检测。

---

#### GET `/api/jobs/{job_id}`（可选 v1.1）

```json
{
  "job_id": "...",
  "status": "running | completed | failed | cancelled",
  "workflow": "start_design",
  "created_at": "ISO8601",
  "terminal_event": null
}
```

---

### 4.3 订阅事件 — SSE Endpoint

#### GET `/api/jobs/{job_id}/events`（推荐）

**Headers：**

```
Accept: text/event-stream
Cache-Control: no-cache
```

**Response：** `200` + `text/event-stream`

---

### 4.4 SSE 帧格式

```
event: <event_name>
data: <JSON>

```

**`data`：** 与现 WS 的 `data` **结构相同**（不包 `{ event, data }`）。

**示例 — 日志：**

```
event: log
data: {"workflow":"fabric_weaver","phase":"images","message":"正在解析面料比例并生成成衣效果图..."}

```

**示例 — Artifact：**

```
event: artifact
data: {"workflow":"fabric_weaver","phase":"images","filename":"garment_1.png","mime_type":"image/png","content":"<base64>","section_key":null}

```

**终端 — 成功：**

```
event: done
data: {"job_id":"...","status":"completed","workflow":"fabric_weaver","phase":"images","session_id":"..."}

```

**v1 兼容：** 在 `done` 之前 **先** emit 与 WS 同名的 complete 事件（如 `fabric_weaver_images_complete`），便于 UI 渐进迁移。

客户端收到 **`done`** 或致命 **`error`** 后 **`AbortController.abort()`**。

---

### 4.5 心跳

每 15–30 秒：

```
: ping

```

---

### 4.6 断线重连

| 策略 | 说明 |
|------|------|
| **Last-Event-ID** | 需服务端缓冲或 `after=<seq>` |
| **v1 简化** | 断线视为失败，提示重试 |
| **Veo 长任务** | 重连需 idempotent job 或 `GET /jobs/{id}` |

---

### 4.7 取消作业

#### DELETE `/api/jobs/{job_id}`（v1.1 推荐）

服务端取消 asyncio task；客户端 `abort()` SSE。

---

### 4.8 Phase 5 优化（非阻塞）

| 优化 | 说明 |
|------|------|
| **multipart/form-data** | 避免 JSON Base64 +33% |
| **预签名 GCS 上传** | workflow 只传 `gcs_uri` |
| **Artifact Signed URL** | SSE `artifact` 只含 `url` |

---

## 5. 后端实现要点

### 5.1 模块划分

```
src/ai_fashion_house/web/
├── api.py           # 现有；逐步 deprecate /ws
├── emitter.py       # EventEmitter + WebSocketEmitter + SSEEmitter
├── jobs.py          # JobRegistry
├── sse.py           # sse_generator, heartbeat
└── workflows.py     # REST 入口，复用 handle_* 逻辑
```

### 5.2 EventEmitter 抽象

```python
class EventEmitter(Protocol):
    async def emit(self, event: str, data: Any) -> None: ...
```

重构目标：`handle_fabric_weaver_images`、`handle_fabric_weaver_video`、`handle_garment_three_view`、`handle_library_generate_video`、`handle_event`、`send_artifacts`、`send_state` 均接受 `EventEmitter`。

### 5.3 Job Registry

**开发（单实例）：** `dict[job_id, Job]`，含 `asyncio.Queue` + 后台 `asyncio.Task`

**生产（多实例）：** Redis 或 session affinity + 同实例 POST/SSE

### 5.4 依赖

- 可选：`sse-starlette`
- 或：`StreamingResponse` + 手动 SSE 格式化

---

## 6. 前端集成设计

### 6.1 AgentStreamContext（替代 WebSocketProvider）

- `checkApiHealth()` — `GET /api/`
- `runWorkflow(path, body, { onEvent, signal })` — POST → fetchEventSource
- `abortJob()` — `AbortController`

```javascript
import { fetchEventSource } from '@microsoft/fetch-event-source';

export async function runWorkflow(workflowPath, body, { onEvent, signal }) {
  const res = await fetch(`/api/workflows/${workflowPath}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
    credentials: 'include',
  });
  if (!res.ok) throw new Error(await res.text());
  const { job_id, stream_url } = await res.json();

  const streamUrl = stream_url.startsWith('http')
    ? stream_url
    : `${window.location.origin}${stream_url}`;

  await fetchEventSource(streamUrl, {
    method: 'GET',
    headers: { Accept: 'text/event-stream' },
    signal,
    credentials: 'include',
    onmessage(ev) {
      if (!ev.data) return;
      const data = JSON.parse(ev.data);
      onEvent(ev.event, data);
      if (ev.event === 'done') throw new Error('STREAM_DONE');
    },
    onerror(err) {
      if (err.message === 'STREAM_DONE') throw err;
      throw err;
    },
  });

  return job_id;
}
```

### 6.2 页面改造对照

| 路由 / 页面 | WebSocket 现状 | SSE 目标 |
|------------|---------------|---------|
| `/design-studio` | `readyState` + `start_design` | health + POST + SSE |
| `/panorama-weaver` | `start_fabric_weaver` / `fabric_weaver_video` | 两次 POST + SSE |
| `/garment-three-view` | `start_garment_three_view` | POST + SSE |
| `/library` | REST + WS 视频 | REST + POST library/video + SSE |
| Default layout | Wifi = WS OPEN | Wifi = API health |
| `App.jsx` | 全局 `lastJsonMessage` | 逻辑迁入 DesignStudio `onEvent` |

### 6.3 事件处理迁移

```javascript
// 前
const { event, data } = lastJsonMessage;

// 后
onEvent(event, data) { ... }
```

PanoramaWeaver 已用 [`workflows.js`](../ui/src/constants/workflows.js) canonical 常量 — SSE 应 emit 相同事件名。

### 6.4 依赖变更

| 操作 | 包 |
|------|-----|
| 添加 | `@microsoft/fetch-event-source` |
| 移除（Phase 4） | `react-use-websocket` |

---

## 7. Cloud Run、会话与 Scaling

### 7.1 InMemoryRunner 与 Job queue（最高风险）

- ADK `InMemoryRunner` 在进程内存
- Fabric Weaver 视频依赖 GCS + 作品库 `session_id`（跨实例可读），但 **Job queue 在内存**

**SSE 风险：** POST 与 `GET .../events` 不同实例 → queue 丢失。

**缓解：**

1. **v1 必须：** `--session-affinity` + `credentials: 'include'`
2. **中期：** 预发 `max-instances=1`
3. **长期：** Redis job registry；ADK session 外置

### 7.2 超时与 Veo

Cloud Run `timeout=3600` 仍需要；SSE 与 WS 对 worker 占用等价。

### 7.3 Session affinity

| 场景 | 是否需要 |
|------|---------|
| 单实例 | 否 |
| 多实例 + 内存 Job Registry | **是** |
| 多实例 + Redis | 可不依赖 |

### 7.4 GCP 费用

见 [GCP_COST_ANALYSIS.md](GCP_COST_ANALYSIS.md)：协议切换对费用影响可忽略。

---

## 8. 利弊对比

| 维度 | WebSocket | SSE + fetch-event-source |
|------|-----------|---------------------------|
| 代理协作实时 UI | ✅ | ✅ |
| 通信模型 | 单连接全双工 | POST + SSE 下行 |
| 全局连接 | 常连 WS | health + per-job |
| 取消 Veo | `close()` | `AbortController` |
| 多 Tab 并行 | 易串 | 每 job 独立 |
| 防火墙 | 偶发 WS 被拦 | SSE 通常更友好 |
| 实现状态 | 已上线 | 估 7–10 人日 |

---

## 9. 迁移路线图

| 阶段 | 内容 | 主要文件 | 估时 | 验收 |
|------|------|---------|------|------|
| **Phase 0** | EventEmitter 抽象 | `emitter.py`, `api.py` | 1d | WS 行为不变 |
| **Phase 1** | Job + SSE；保留 `/ws` | `jobs.py`, `sse.py`, `workflows.py` | 2–3d | curl POST + SSE 跑通 start-design |
| **Phase 2** | AgentStreamContext + Design Studio | `contexts/`, `DesignStudio/`, `App.jsx` | 1–2d | Design Studio 不依赖 WS |
| **Phase 3** | Panorama Weaver / 三视图 / Library | 3 pages | 2d | 全页 SSE 化 |
| **Phase 4** | 移除 WS；更新 README/DEPLOY | 全栈 | 1d | 无 `react-use-websocket` |
| **Phase 5（可选）** | multipart + Signed URL | agents, api | 2d | artifact 无 Base64 |

**涉及文件：**

- Backend: [`api.py`](../src/ai_fashion_house/web/api.py) + `emitter.py`, `jobs.py`, `sse.py`, `workflows.py`
- Frontend: [`WebSocketContext`](../ui/src/contexts/WebSocketContext/index.jsx) → `AgentStreamContext`；[`main.jsx`](../ui/src/main.jsx)；[`App.jsx`](../ui/src/App.jsx)；DesignStudio、PanoramaWeaver、GarmentThreeView、LibraryPage、Default layout
- Docs: README、DEPLOY（WS URL 章节改为 health + SSE；DEPLOY 中「硬编码 localhost」描述已过时）

---

## 10. 附录 A：WebSocket → SSE 映射

### 10.1 客户端动作

| WebSocket `event` | SSE 等价 |
|-------------------|---------|
| `start_design` | `POST /api/workflows/start-design` |
| `start_fabric_weaver` / `start_lace_visual` | `POST /api/workflows/fabric-weaver/images` |
| `fabric_weaver_video` / `lace_visual_video` | `POST /api/workflows/fabric-weaver/video` |
| `start_garment_three_view` | `POST /api/workflows/garment-three-view` |
| `library_generate_video` | `POST /api/workflows/library/video` |
| （连接就绪） | `GET /api/` |

### 10.2 服务端事件

| WebSocket `event` | SSE | `data` |
|-------------------|-----|--------|
| `log` … `state` | 同名 | 不变 |
| `fabric_weaver_*_complete` / legacy | 先原名，再 `done` | `workflow`: `fabric_weaver` |
| `garment_three_view_complete` | 同上 | 不变 |
| `library_video_complete` | 同上 | 不变 |

---

## 11. 附录 B：关键代码引用

WebSocket 入口：

```183:214:src/ai_fashion_house/web/api.py
@api.websocket("/ws")
async def websocket_receiver(websocket: WebSocket):
    ...
    while True:
        message = await websocket.receive_json()
        event_type = message.get("event")
        ...
        if event_type in (FABRIC_WEAVER_WS_START, FABRIC_WEAVER_WS_START_LEGACY):
            await handle_fabric_weaver_images(websocket, data)
```

前端全局连接：

```11:19:ui/src/contexts/WebSocketContext/index.jsx
export const WebSocketProvider = ({children}) => {
    const {
        sendJsonMessage,
        lastJsonMessage,
        readyState,
    } = useWebSocket(WS_URL, {
        share: true,
        shouldReconnect: () => true,
    });
```

Design Studio 发起任务：

```93:96:ui/src/pages/DesignStudio/index.jsx
    sendJsonMessage({
      event: 'start_design',
      data: { prompt: inputValue },
    });
```

全局 WS → React Query（迁移时替换）：

```11:33:ui/src/App.jsx
  useEffect(() => {
    if (!lastJsonMessage) return;
    const { event, data } = lastJsonMessage;
    ...
  }, [lastJsonMessage, queryClient]);
```

---

## 12. 附录 C：实现检查清单

**Phase 0–1 后端**

- [ ] `EventEmitter` / `SSEEmitter` / `WebSocketEmitter`
- [ ] `JobRegistry` + `GET /jobs/{id}/events`
- [ ] `POST /workflows/start-design` → 202 + SSE 事件序列
- [ ] affinity：POST cookie + SSE `credentials: 'include'`

**Phase 2–4 前端**

- [ ] `AgentStreamContext` + `runWorkflow`
- [ ] Design Studio：`onEvent` 替代 `App.jsx` 全局监听
- [ ] Panorama Weaver / 三视图 / Library
- [ ] Layout health indicator
- [ ] 移除 `WebSocketProvider`

**文档 / 运维**

- [x] README / DEPLOY 同步 SSE 架构
- [x] `scripts/deploy-gcp.sh` 验证 workflow 路由 + session-affinity 说明

---

## 13. 参考链接

- [@microsoft/fetch-event-source](https://github.com/Azure/fetch-event-source)
- [MDN: Server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events)
- [Cloud Run WebSocket / session affinity](https://cloud.google.com/run/docs/triggering/websockets)
- [FastAPI StreamingResponse](https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse)

---

## 修订记录

| 版本 | 日期 | 变更 |
|------|------|------|
| v1.0 | — | 初版 RFC |
| v1.1 | 2026-06-28 | 对照还原后代码库：`fabric_weaver` / PanoramaWeaver / DesignStudio 路由；legacy 双轨事件；`App.jsx`；动态 WS URL；REST `/library`；WS 必要性评审；SSE 实时 UI 结论；REST 路径 `fabric-weaver`；迁移阻塞/非阻塞拆分；Phase 验收与检查清单；修正代码行号 |
