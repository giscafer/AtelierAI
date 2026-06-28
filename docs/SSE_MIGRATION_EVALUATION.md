# SSE 改造评估：SSE + @microsoft/fetch-event-source

> 本文档评估将 Atelier AI（ai-fashion-house）实时通信从 **WebSocket** 迁移至 **SSE（Server-Sent Events）+ [@microsoft/fetch-event-source](https://github.com/Azure/fetch-event-source)** 的可行性、目标架构、API 协议规范（RFC）与迁移路线。
>
> **当前状态：** 生产仍使用 WebSocket（`/api/ws`）。本文为评估与 RFC，**不含已实现代码**。

相关文档：[GCP 成本分析](GCP_COST_ANALYSIS.md) · [DEPLOY.md](../DEPLOY.md) · [README.md](../README.md)

---

## 1. 摘要与建议

### 1.1 结论

| 问题 | 建议 |
|------|------|
| 是否推荐迁移？ | **有条件推荐** — 若目标是标准化 HTTP、改进任务取消、支持多作业并行，而非为了省 GCP 费用 |
| 推荐架构？ | **Job 模式**：`POST` 启动作业 → 返回 `job_id` → `fetchEventSource` 订阅 SSE 流 |
| 是否用一条全局 SSE 长连接替代 WS？ | **不推荐** — SSE 单向；当前需在任意时刻发送 prompt / Base64 图片，必须 REST 上行 + SSE 下行 |
| 迁移优先级？ | 先解决 **InMemoryRunner 会话亲和** 与 **artifact Signed URL**，再切协议 |

### 1.2 一句话对比

- **WebSocket（现状）：** 一条持久全双工连接，客户端 `sendJsonMessage`，服务端 `send_json`，全局 `WebSocketProvider`。
- **SSE（目标）：** 每次工作流 = 一次 REST 提交 + 一条短生命周期 SSE 流；无全局「已连接」概念，改为 health check + per-job streaming。

---

## 2. 现状：WebSocket 架构

### 2.1 连接与依赖

| 项 | 说明 |
|----|------|
| 后端 | [`src/ai_fashion_house/web/api.py`](../src/ai_fashion_house/web/api.py) — `@api.websocket("/ws")` |
| 前端 | [`ui/src/contexts/WebSocketContext/index.jsx`](../ui/src/contexts/WebSocketContext/index.jsx) |
| npm | `react-use-websocket` ^4.13.0 |
| URL | `wss://<host>/api/ws`（或开发环境 `ws://localhost:8080/api/ws`） |
| 消息大小 | `WS_MAX_SIZE` 默认 32MB（[`cli.py`](../src/ai_fashion_house/cli.py)） |

所有页面共享 **同一条** WebSocket（`share: true`）。侧边栏用 `ReadyState.OPEN` 显示连接状态（[`ui/src/layouts/Default/index.jsx`](../ui/src/layouts/Default/index.jsx)）。

### 2.2 客户端 → 服务端事件

| `event` | 页面 | `data` 要点 |
|---------|------|------------|
| `start_design` | Home | `prompt`；可选 `user_id`、`session_id` |
| `start_lace_visual` | LaceVisual | `images[]`（Base64 + mime_type）、`session_id`、`extra_constraints`、`include_grid` |
| `lace_visual_video` | LaceVisual | `session_id`、`selected_image`、`scene_description` |
| `start_garment_three_view` | GarmentThreeView | `images[]`、`session_id`、`aspect_ratio` |
| `library_generate_video` | LibraryPage | `item_id`、`scene_description` |

### 2.3 服务端 → 客户端事件

| `event` | 用途 |
|---------|------|
| `log` | 进度 / 连接确认 |
| `error` | 错误（string 或 `{ workflow, message, ... }`） |
| `function_call` | ADK 工具调用 |
| `function_response` | ADK 工具返回 |
| `text_response` | Agent 文本片段 |
| `artifact` | Base64 图片、CSV 等 |
| `state` | ADK session state |
| `lace_visual_images_complete` | Lace 出图阶段结束 |
| `lace_visual_video_complete` | Lace 视频阶段结束 |
| `garment_three_view_complete` | 三视图结束 |
| `library_video_complete` | 作品库视频结束 |

Artifact 经 WebSocket 以 Base64 内联推送（`send_artifacts`）；作品库列表等已走 REST（`/api/library`）。

### 2.4 时序（现状）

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

### 2.5 为何 README 选择 WebSocket

[`README.md`](../README.md) 说明：需要 **全双工** — 同一连接上发送 prompt、上传图片、接收多步 Lace 流程事件。原生 SSE 无法满足「单连接双向」。

---

## 3. 目标架构：Job + SSE + fetch-event-source

### 3.1 设计原则

1. **上行（客户端 → 服务端）：** REST `POST`（JSON 或 future multipart）
2. **下行（服务端 → 客户端）：** SSE `text/event-stream`
3. **一次工作流 = 一个 job_id = 一条 SSE 流**（任务结束即关闭）
4. **事件 payload** 尽量与现有 WS `{ event, data }` 语义兼容，降低 UI 迁移成本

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
| HTTP 方法 | 仅 GET | **支持 POST**（Lace/三视图需带 Body 启流） |
| 自定义 Headers | 否 | 是（Auth、Accept） |
| 取消长任务 | 需关闭连接 | **`AbortController.signal`** |
| 重试策略 | 浏览器默认 | 可配置 `onerror` |
| React 集成 | 需自行封装 | Promise + 回调，易包 Context |

> **注意：** 若 SSE 订阅仅用 GET（job 已在 POST 阶段创建），也可用原生 `EventSource`；但 POST+SSE 单请求模式与 fetch-event-source 更匹配。

---

## 4. API / 事件协议 RFC

以下为建议的 **v1 协议**。实现时可与 WebSocket 并行一段时间（Phase 1）。

### 4.1 通用约定

- **Base path：** `/api`（与现有 FastAPI `root_path` 一致）
- **Content-Type（POST）：** `application/json`
- **Content-Type（SSE）：** `text/event-stream; charset=utf-8`
- **认证（未来）：** `Authorization: Bearer <token>`；v1 与现网相同（无鉴权）
- **错误响应（POST）：** 标准 HTTP 4xx/5xx + `{ "detail": "..." }`

### 4.2 启动作业 — REST Endpoints

#### POST `/api/workflows/start-design`

Start Design（marketing_agent + ADK）。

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

#### POST `/api/workflows/lace-visual/images`

Lace 面料分析 + 成衣出图。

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

**Response:** 同 4.2 结构，`workflow`: `"lace_visual"`，`phase`: `"images"`（可放在响应或首个 SSE 事件）。

---

#### POST `/api/workflows/lace-visual/video`

Lace 场景视频（依赖同 `session_id` 的已生成图）。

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

健康检查。用于替代 WebSocket「连接就绪」检测：

```json
{ "message": "Atelier AI API is running!" }
```

---

#### GET `/api/jobs/{job_id}`（可选）

查询 job 状态（SSE 断线重连时）：

```json
{
  "job_id": "...",
  "status": "running | completed | failed",
  "workflow": "start_design",
  "created_at": "ISO8601",
  "terminal_event": null
}
```

---

### 4.3 订阅事件 — SSE Endpoint

#### GET `/api/jobs/{job_id}/events`（推荐）

创建 job 后，客户端对该 URL 发起 SSE 订阅。

**Headers（客户端）：**

```
Accept: text/event-stream
Cache-Control: no-cache
```

**Response：** `200` + `text/event-stream`，body 为 SSE 帧序列。

**备选：POST `/api/jobs/{job_id}/events`**

若希望 POST 阶段携带额外参数并立即打开流，可用 fetch-event-source 的 POST 模式；job 须在 POST 创建阶段已写入 registry。

---

### 4.4 SSE 帧格式

每条业务事件：

```
event: <event_name>
data: <JSON>

```

**JSON `data` 字段：** 与现 WebSocket 的 `data` 对象 **结构相同**（不重复包一层 `{ event, data }`）。`event` 类型由 SSE 的 `event:` 行指定。

**示例 — 日志：**

```
event: log
data: {"workflow":"lace_visual","phase":"images","message":"正在解析面料比例并生成成衣效果图..."}

```

**示例 — Artifact：**

```
event: artifact
data: {"workflow":"lace_visual","phase":"images","filename":"garment_1.png","mime_type":"image/png","content":"<base64>","section_key":null}

```

**示例 — ADK 文本：**

```
event: text_response
data: {"author":"marketing_agent","is_final":false,"text":"..."}

```

**终端事件 — 成功：**

```
event: done
data: {"job_id":"...","status":"completed","workflow":"start_design","session_id":"..."}

```

**终端事件 — 失败：**

```
event: error
data: {"workflow":"lace_visual","phase":"images","message":"..."}

```

客户端收到 `done` 或 `error` 后应 **`AbortController.abort()`** 关闭流。

---

### 4.5 心跳与连接保活

Cloud Run / 反向代理可能在空闲时断开长连接。服务端每 **15–30 秒** 发送 SSE 注释心跳：

```
: ping

```

不计入业务 `onmessage`（无 `data` 行）。

---

### 4.6 断线重连

| 策略 | 说明 |
|------|------|
| **Last-Event-ID** | SSE 标准；服务端需缓冲事件或支持 `GET /jobs/{id}?after=<seq>` |
| **v1 简化** | 断线视为 job 失败，UI 提示用户重试（与 WS 断开行为类似） |
| **fetch-event-source** | `onerror` 中根据 HTTP 状态决定是否重连；** Veo 长任务** 重连需 idempotent job 或状态查询 |

---

### 4.7 取消作业

#### DELETE `/api/jobs/{job_id}`（可选 v1.1）

服务端取消 asyncio task / 标记 cancelled；客户端同时 `abort()` SSE。

---

### 4.8 Phase 2 优化（RFC 附录）

| 优化 | 说明 |
|------|------|
| **multipart/form-data** | Lace / 三视图上传文件，避免 JSON Base64 +33% 膨胀 |
| **预签名 GCS 上传** | `POST /uploads` → 客户端直传 GCS → workflow 只传 `gcs_uri` |
| **Artifact Signed URL** | SSE `artifact` 事件只含 `url`，不含 Base64（降 egress / 消息体） |

---

## 5. 后端实现要点（RFC）

### 5.1 模块划分（建议）

```
src/ai_fashion_house/web/
├── api.py           # 现有路由；逐步 deprecate /ws
├── jobs.py          # JobRegistry, create_job, get_job
├── sse.py           # sse_generator, format_sse_event
└── workflows.py     # 各 workflow 入口，复用现有 handle_* 逻辑
```

### 5.2 EventEmitter 抽象

将现有 `websocket.send_json({ "event": x, "data": y })` 替换为：

```python
class EventEmitter(Protocol):
    async def emit(self, event: str, data: Any) -> None: ...

class WebSocketEmitter: ...   # 现有
class SSEEmitter: ...         # 写入 asyncio.Queue，由 SSE generator 消费
```

`handle_lace_visual_images`、`handle_event`、`send_artifacts` 等改为接受 `EventEmitter`，WebSocket 与 SSE 共用业务逻辑。

### 5.3 Job Registry

**单实例（开发）：**

```python
jobs: dict[str, asyncio.Queue]  # job_id -> event queue
```

**多实例 Cloud Run（生产）：**

- Redis Pub/Sub 或 Memorystore
- 或 **强制 session affinity** + sticky job 路由（见第 6 节）

### 5.4 依赖

- 可选：`sse-starlette`（`EventSourceResponse`）
- 或：`StreamingResponse(media_type="text/event-stream")` + 手动格式化 SSE

---

## 6. 前端集成设计

### 6.1 AgentStreamContext（替代 WebSocketProvider）

**职责：**

- `checkApiHealth()` — `GET /api/`
- `runWorkflow(path, body, handlers)` — POST → fetchEventSource → 分发事件
- `abortJob(jobId)` — 取消进行中的 SSE

**伪代码：**

```javascript
import { fetchEventSource } from '@microsoft/fetch-event-source';

export async function runWorkflow(workflowPath, body, { onEvent, signal }) {
  const res = await fetch(`/api/workflows/${workflowPath}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw new Error(await res.text());
  const { job_id, stream_url } = await res.json();

  await fetchEventSource(stream_url, {
    method: 'GET',
    headers: { Accept: 'text/event-stream' },
    signal,
    onmessage(ev) {
      const data = JSON.parse(ev.data);
      onEvent(ev.event, data);
      if (ev.event === 'done' || ev.event === 'error') {
        throw new Error('STREAM_DONE'); // 终止 fetchEventSource 循环
      }
    },
    onerror(err) {
      if (err.message === 'STREAM_DONE') throw err;
      // 其他错误：重试或抛出
    },
  });

  return job_id;
}
```

### 6.2 页面改造对照

| 页面 | WebSocket 现状 | SSE 目标 |
|------|---------------|---------|
| Home | `readyState` + `start_design` | health + `POST start-design` + SSE |
| LaceVisual | `start_lace_visual` / `lace_visual_video` | 两次 workflow POST + SSE |
| GarmentThreeView | `start_garment_three_view` | POST + SSE |
| LibraryPage | REST 列表 + WS 视频 | REST 列表 + POST library/video + SSE |
| Default layout | Wifi = WS OPEN | Wifi = API health OK；作业中单独 indicator |

### 6.3 事件处理迁移

现有模式：

```javascript
const { event, data } = lastJsonMessage;
if (event === 'artifact') { ... }
```

迁移后：

```javascript
onEvent(event, data) {
  if (event === 'artifact') { ... }
}
```

**业务 handler 可 largely 复用**，仅消息来源从 `lastJsonMessage` 改为 callback。

### 6.4 依赖变更

| 操作 | 包 |
|------|-----|
| 添加 | `@microsoft/fetch-event-source` |
| 迁移完成后移除 | `react-use-websocket` |

---

## 7. Cloud Run、会话与 Scaling

### 7.1 InMemoryRunner（最高风险）

[`create_adk_session`](../src/ai_fashion_house/web/api.py) 与 Lace `session_id` 状态均在 **进程内存**。

**WebSocket 现状：** [`DEPLOY.md`](../DEPLOY.md) 配置 `--session-affinity`，同一客户端粘在同一 Cloud Run 实例。

**SSE 风险：** `POST /workflows/*` 与 `GET /jobs/{id}/events` 若落到 **不同实例** → ADK session 丢失、Lace 视频找不到已生成图。

**缓解方案（优先级）：**

1. **短期：** 保持 session affinity；POST 响应 Set-Cookie / 客户端后续 SSE 请求带同一 affinity
2. **中期：** 开发环境 `max-instances=1`；生产 Job 与消费者同实例绑定
3. **长期：** Redis/DB 外置 ADK session；Lace 中间产物只依赖 GCS（已基本满足）

### 7.2 超时与 Veo

- Veo 轮询仍阻塞 worker（[`genai_client.py`](../src/ai_fashion_house/utils/genai_client.py) `wait_for_operation`）
- Cloud Run `timeout=3600` 仍然需要
- SSE 与 WS 在「长请求占用实例」上等价

### 7.3 Session affinity 是否仍需要？

| 场景 | 是否需要 |
|------|---------|
| 单实例 | 否 |
| 多实例 + 内存 Job Registry | **是** |
| 多实例 + Redis Job/Event | 可不依赖 affinity |

### 7.4 GCP 费用

详见 [GCP_COST_ANALYSIS.md](GCP_COST_ANALYSIS.md)：**WS ↔ SSE 对账单影响可忽略**。更值得做的是 artifact Signed URL，与协议无关。

---

## 8. 利弊对比

| 维度 | WebSocket（现状） | SSE + fetch-event-source |
|------|------------------|---------------------------|
| 通信模型 | 单连接全双工 | POST 上行 + SSE 下行 |
| 全局连接状态 | `WebSocketProvider` 常连 | Health check + 按 job 建流 |
| 大图上传 | WS JSON Base64 | REST POST（可演进 multipart） |
| 取消 Veo 长任务 | `close()` | `AbortController`（更标准） |
| 多 Tab 并行作业 | 单连接串行处理 | 每 job 独立流（更清晰） |
| 企业代理 / 防火墙 | 偶发 WS 被拦 | SSE 通常更友好 |
| Cloud Run 多实例 | session-affinity 已配 | 同样需亲和或外置 state |
| 实现状态 | **已上线** | 需 7–10 人日 |
| GCP 费用 | 基准 | 几乎相同 |

---

## 9. 迁移路线图

| 阶段 | 内容 | 主要文件 | 估时 |
|------|------|---------|------|
| **Phase 0** | EventEmitter 抽象 + 本文 RFC 评审 | `api.py` 预备重构 | 1d |
| **Phase 1** | Job API + SSE endpoint；**保留 `/ws` 并行** | `jobs.py`, `sse.py`, `api.py` | 2–3d |
| **Phase 2** | `AgentStreamContext` + Home 页试点 | `contexts/`, `Home/` | 1–2d |
| **Phase 3** | Lace / 三视图 / Library 迁移 | 3 pages | 2d |
| **Phase 4** | 移除 WS、更新 DEPLOY/README、验证 affinity | 全栈 | 1d |
| **Phase 5（可选）** | multipart + artifact Signed URL | `api.py`, agents | 2d |

**完整迁移涉及文件：**

- Backend: [`api.py`](../src/ai_fashion_house/web/api.py)，新增 `jobs.py`、`sse.py`、`workflows.py`
- Frontend: [`WebSocketContext`](../ui/src/contexts/WebSocketContext/index.jsx) → `AgentStreamContext`；[`main.jsx`](../ui/src/main.jsx)；Home、LaceVisual、GarmentThreeView、LibraryPage、Default layout
- Docs: README、DEPLOY

---

## 10. 附录 A：WebSocket → SSE 映射表

### 10.1 客户端动作

| WebSocket `event` | SSE 等价 |
|-------------------|---------|
| `start_design` | `POST /api/workflows/start-design` |
| `start_lace_visual` | `POST /api/workflows/lace-visual/images` |
| `lace_visual_video` | `POST /api/workflows/lace-visual/video` |
| `start_garment_three_view` | `POST /api/workflows/garment-three-view` |
| `library_generate_video` | `POST /api/workflows/library/video` |
| （连接就绪） | `GET /api/` health |

### 10.2 服务端事件

| WebSocket `event` | SSE `event:` 行 | `data` 是否变化 |
|-------------------|----------------|----------------|
| `log` | `log` | 不变 |
| `error` | `error` | 不变 |
| `function_call` | `function_call` | 不变 |
| `function_response` | `function_response` | 不变 |
| `text_response` | `text_response` | 不变 |
| `artifact` | `artifact` | 不变（Phase 5 可改 URL） |
| `state` | `state` | 不变 |
| `lace_visual_images_complete` | `done` 或保留原名 | 建议 `done` + `phase` 字段 |
| `lace_visual_video_complete` | 同上 | 同上 |
| `garment_three_view_complete` | 同上 | 同上 |
| `library_video_complete` | 同上 | 同上 |

**统一终端事件建议：** 业务 complete 事件可合并为 `done`，在 `data` 中带 `workflow` + `phase`；或保留原 event 名并在之后发送 `done`（v1 推荐 **保留原名 + 最终 `done`**，兼容现有 UI switch-case）。

---

## 11. 附录 B：关键代码引用（现状）

WebSocket 入口与事件循环：

```153:191:src/ai_fashion_house/web/api.py
@api.websocket("/ws")
async def websocket_receiver(websocket: WebSocket):
    ...
    while True:
        message = await websocket.receive_json()
        event_type = message.get("event")
        data = message.get("data", {})
        ...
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

图片上传压缩（SSE 后仍建议在 POST body 前执行）：

```47:49:ui/src/lib/compressImage.js
export async function compressImageForUpload(file, options = {}) {
  const maxDimension = options.maxDimension ?? DEFAULT_MAX_DIMENSION;
  const maxBytes = options.maxBytes ?? DEFAULT_MAX_BYTES;
```

---

## 12. 参考链接

- [@microsoft/fetch-event-source](https://github.com/Azure/fetch-event-source)
- [MDN: Server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events)
- [Cloud Run WebSocket / session affinity](https://cloud.google.com/run/docs/triggering/websockets)
- [FastAPI StreamingResponse](https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse)
