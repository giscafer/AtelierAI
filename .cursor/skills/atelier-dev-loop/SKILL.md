---
name: atelier-dev-loop
description: >-
  Atelier AI 功能开发、单元测试、文档与 GCP 部署闭环。在实现新功能、改 API/UI/SSE
  workflow、写测试、本地验证、deploy-gcp 部署或排查 Cloud Run 问题时使用。
---

# Atelier AI 开发闭环

## 何时启用

- 新功能 / bugfix / 重构（后端、前端、Agent）
- 新增或修改 REST workflow、SSE 事件、Job Registry
- 编写或补充测试
- 更新 README / DEPLOY / 部署脚本
- 执行 `./scripts/deploy-gcp.sh` 或 GitHub Actions 部署

Cursor Rule [`.cursor/rules/atelier-dev-loop.mdc`](../../rules/atelier-dev-loop.mdc) 在以下路径生效：`src/**`、`ui/**`、`tests/**`、`.github/workflows/**`、`scripts/deploy-gcp.sh`、`scripts/setup-github-actions-sa.sh`、`Dockerfile`。

## 架构速查

| 层 | 路径 | 约定 |
|----|------|------|
| REST + SSE | `src/ai_fashion_house/web/api.py` | `POST /api/workflows/*` → 202 + `stream_url` |
| 业务 | `web/workflows.py` | 通过 `QueueEmitter` 发事件，结束时 `done` + `close` |
| Job | `web/jobs.py` | 内存 Registry；多实例需 `--session-affinity` |
| SSE | `web/sse.py` | `text/event-stream` + 心跳 |
| 前端流 | `ui/src/lib/agentStream.js` | `runWorkflow` + `@microsoft/fetch-event-source` |
| Context | `ui/src/contexts/AgentStreamContext/` | `isApiHealthy` + `runWorkflowJob` |

**禁止**重新引入 WebSocket / `react-use-websocket`。实时通信用 REST 上行 + SSE 下行。

参考：[docs/SSE_MIGRATION_EVALUATION.md](../../../docs/SSE_MIGRATION_EVALUATION.md)、[DEPLOY.md](../../../DEPLOY.md)

---

## 闭环流程（必须按序完成，不可跳过验证）

### 1. 需求与设计

- [ ] 明确改动属于哪个 workflow（`start-design` / `fabric-weaver` / `garment-three-view` / `library/video`）
- [ ] 若涉及 SSE 事件：定义 `event:` 名与 `data` 结构（与现有 WS 语义兼容）
- [ ] 若涉及多实例：确认 Job 是否依赖 session affinity 或需外置 state
- [ ] 最小化 diff，匹配现有命名（`fabric_weaver` canonical，`lace_visual` legacy）

### 2. 实现

**后端**

- [ ] 业务逻辑放在 `workflows.py`，通过 `EventEmitter` / `QueueEmitter` 推送
- [ ] 新 workflow 在 `api.py` 注册 `POST /workflows/...`，返回 `JobStartResponse`
- [ ] 错误路径：`error` 事件 → `done(status=failed)` → `close`
- [ ] 大 payload 日志用 `_summarize_ws_payload` 同类脱敏，勿打满 Base64

**前端**

- [ ] 用 `runWorkflowJob(path, body, onEvent)`，勿用全局 `lastJsonMessage`
- [ ] 按钮门禁用 `isApiHealthy`，文案用 `common.apiOffline` / `*.apiError`
- [ ] 长任务支持 `abortJob()`（页面 unmount 或取消）
- [ ] 管理类危险操作交互都需要二次弹窗确认

**文档（按影响范围）**

- [ ] API/协议变更 → `docs/SSE_MIGRATION_EVALUATION.md`
- [ ] 部署/验证变更 → `DEPLOY.md`
- [ ] 用户可见行为 → `README.md`

### 3. 单元测试与静态检查

测试目录：`tests/`（pytest + FastAPI `TestClient`）。

**必须运行的命令：**

```bash
# 后端：新增/修改 API 或 workflow 后
uv run pytest tests/ -q

# 前端：修改 ui/ 后
cd ui && npm run lint && npm run build
```

**CI：** push / PR 时 [`.github/workflows/test.yml`](../../../.github/workflows/test.yml) 自动执行上述检查（无需 GCP 凭证）。

**后端测试编写约定**

- 文件：`tests/test_api_*.py`、`tests/test_workflows_*.py`
- 用 `TestClient(api)` 测路由存在性与校验（如空 body → 422）
- Workflow 测 `QueueEmitter` / job 生命周期时 **mock** `run_garment_generation` 等外部 Agent 调用，避免真实 Vertex 请求
- SSE：可测 `format_sse_event`、job queue 消费顺序（complete → done）

**最低覆盖（每个新 workflow）**

- [ ] `POST /workflows/<name>` 缺参 → 4xx
- [ ] 合法请求 → 202 + `job_id` + `stream_url`
- [ ] `GET /jobs/{id}/events` job 不存在 → 404

无测试的 bugfix：至少补一条回归用例。

### 4. 本地集成验证

```bash
# 终端 1
uv run ai-fashion-house start --reload --workers 1

# 终端 2
cd ui && npm run dev
```

- [ ] `GET http://localhost:8080/api/` → 200
- [ ] 侧边栏 **API connected**
- [ ] 手动走通受影响页面（Design Studio / Panorama Weaver / 三视图 / Library）
- [ ] 可选：`curl -N` 订阅 SSE 或浏览器 Network 查看 `text/event-stream`

Docker 本地（发布前）：

```bash
docker build -t ai-fashion-house:local .
docker run --rm -p 8080:8080 --env-file .env ai-fashion-house:local
```

### 5. 提交

- [ ] 遵循 [.cursor/rules/git-commit-messages.mdc](../../rules/git-commit-messages.mdc)：**中文** commit message
- [ ] 不提交 `.env`、密钥、`ui/node_modules`
- [ ] 仅用户明确要求时 `git commit`；不主动 push

### 6. GCP 部署

**前置：** `.env` 含 `GOOGLE_CLOUD_PROJECT`、`MEDIA_FILES_BUCKET_GCS_URI` 等（见 DEPLOY.md）。

```bash
./scripts/deploy-gcp.sh              # build + deploy + verify
./scripts/deploy-gcp.sh --deploy     # 仅部署（改 env 后）
./scripts/deploy-gcp.sh --verify     # 仅健康检查
```

GitHub Actions：`.github/workflows/test.yml`（push/PR 自动 pytest + lint/build）；`.github/workflows/deploy-gcp.yml`（手动部署，需 `GCP_ENV_FILE` 等 secrets）。

**部署硬性要求**

- Cloud Run `--workers 1`（Dockerfile CMD 已设）
- `--session-affinity`（`deploy-gcp.sh` 已设）— SSE POST 与 GET 须同实例
- `--timeout 3600`（Veo 长任务）

**脚本自动验证**

- [ ] `GET $SERVICE_URL/api/` 成功
- [ ] `POST $SERVICE_URL/api/workflows/start-design` + `{}` → **422**（非 404）

### 7. 部署后验收

- [ ] 浏览器打开 `$SERVICE_URL`，API connected
- [ ] 受影响 workflow 端到端跑通
- [ ] `gcloud run services logs read ai-fashion-house --region $REGION --limit 50` 无权限/崩溃

---

## 故障速查

| 现象 | 检查 |
|------|------|
| 按钮灰色 | `/api/` 是否 200 |
| SSE 无事件 | session-affinity；或 `max-instances=1` 排查 |
| job 404 | POST 与 GET 是否同实例 |
| 422 变 404 | 镜像是否含最新 `api.py` / 静态 UI 是否 rebuild |

---

## 产出清单（Agent 收尾时汇报）

1. 改了什么、为什么
2. 运行的测试/命令及结果
3. 是否更新文档
4. 若已部署：Service URL + 验证结果
5. 未做项及原因（如未跑 GCP、缺 credentials）
