# Atelier AI — GCP 部署指南

本文档说明如何将 **前端（React）与后端（FastAPI + ADK）** 统一部署到 Google Cloud Platform。

推荐方案：**单体 Cloud Run** — 将 Vite 构建产物嵌入 Python 包，一个容器同时提供静态 UI 与 **REST + SSE** API。

## 架构概览

```
Browser
   │
   ▼
Cloud Run (https://your-service.run.app)
   ├── /                              → React 静态页
   ├── POST /api/workflows/*          → 启动作业（返回 job_id）
   ├── GET  /api/jobs/{id}/events     → SSE 事件流（text/event-stream）
   ├── /api/library                   → 作品库 REST
   └── GET /api/                      → 健康检查

Cloud Run 容器内 ADK Agent
   ├── BigQuery       → MET RAG 向量检索
   ├── GCS            → 生成图片/视频存储
   └── Vertex AI      → Gemini / Imagen / Veo
```

同域部署时，前端对 `/api/*` 使用相对路径 + `credentials: 'include'`，无需配置 WebSocket URL 或额外 CORS。

---

## 前置条件

- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install)（`gcloud` CLI）
- Python 3.11.11+（本地 RAG 初始化与测试）
- Node.js 18+（本地构建前端，或由 Docker 多阶段构建完成）
- GCP 项目已开通：**BigQuery**、**Vertex AI**、**Imagen 4**、**Veo 3**

---

## 第一步：GCP 项目与认证

```bash
gcloud init
gcloud auth application-default login

export PROJECT_ID=<your-project-id>
export REGION=us-central1
gcloud config set project $PROJECT_ID
```

---

## 第二步：启用 API

```bash
gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com \
  aiplatform.googleapis.com \
  bigquery.googleapis.com \
  bigqueryconnection.googleapis.com \
  storage.googleapis.com \
  --project=$PROJECT_ID
```

---

## 第三步：创建 GCS 媒体桶

生成的图片与视频会写入此桶：

```bash
export BUCKET_NAME=<your-bucket-name>
gsutil mb -l $REGION gs://$BUCKET_NAME
```

记下 URI：`gs://$BUCKET_NAME`，后续环境变量 `MEDIA_FILES_BUCKET_GCS_URI` 需要用到。

**作品库 30 天自动清理**（可选，推荐）：生成的图片会额外写入 `library/images/` 前缀，可配置生命周期规则自动删除超过 30 天的对象：

```bash
gsutil lifecycle set scripts/gcs-library-lifecycle.json gs://$BUCKET_NAME
```

---

## 第四步：配置环境变量

在项目根目录创建 `.env`（本地开发与 RAG 初始化用，**不要提交到 Git，不要打入 Docker 镜像**）：

```env
GOOGLE_GENAI_USE_VERTEXAI=1
GOOGLE_API_KEY=<your_google_api_key>
GOOGLE_CLOUD_PROJECT=<your-project-id>
GOOGLE_CLOUD_LOCATION=us-central1

# RAG settings
BIGQUERY_DATASET_ID=met_data
BIGQUERY_CONNECTION_ID=met_data_conn
BIGQUERY_REGION=US

# Embeddings and captioning models
BIGQUERY_EMBEDDINGS_MODEL_ID=embeddings_model
BIGQUERY_EMBEDDINGS_MODEL=text-embedding-005
BIGQUERY_CAPTIONING_MODEL_ID=gemini_model
BIGQUERY_CAPTIONING_MODEL=gemini-2.5-flash
BIGQUERY_TABLE_ID=fashion_ai_met
BIGQUERY_VECTOR_INDEX_ID=met_data_index

VEO2_MODEL_ID=veo-3.0-generate-preview
IMAGEN_MODEL_ID=gemini-2.5-flash-image

MEDIA_FILES_BUCKET_GCS_URI=gs://<your-bucket-name>

# Library (optional)
LIBRARY_RETENTION_DAYS=30
LIBRARY_SIGNED_URL_MINUTES=60

# User system — Firebase Auth + Firestore (A1–A3)
FIREBASE_PROJECT_ID=<same-as-GOOGLE_CLOUD_PROJECT>
# 大陆部署：后端 REST 代理 + Cookie（详见 docs/MAINLAND_ACCESS_DESIGN.md）
# AUTH_CLIENT_MODE=proxy
# FIREBASE_WEB_API_KEY=<same-as-VITE_FIREBASE_API_KEY>
# LIBRARY_USE_API_PROXY=1
# AUTH_COOKIE_SECURE=1
# 本地开发可跳过鉴权（内存 Firestore + 默认 admin 账号）：
# AUTH_DISABLED=1
```

**前端构建**（`ui/.env` 或 CI 注入 `VITE_*`）：

```env
# 海外（默认）：Firebase Web SDK
# VITE_AUTH_CLIENT_MODE=sdk
VITE_FIREBASE_API_KEY=<firebase-web-api-key>
VITE_FIREBASE_AUTH_DOMAIN=<project-id>.firebaseapp.com
VITE_FIREBASE_PROJECT_ID=<project-id>
VITE_FIREBASE_APP_ID=<firebase-app-id>
VITE_FIREBASE_STORAGE_BUCKET=<project-id>.firebasestorage.app
VITE_FIREBASE_MESSAGING_SENDER_ID=<sender-id>
VITE_FIREBASE_MEASUREMENT_ID=<ga-measurement-id>

# 大陆：无需 VITE_FIREBASE_*，邮箱密码走同域 /api/auth/*
# VITE_AUTH_CLIENT_MODE=proxy

# 与后端 AUTH_DISABLED=1 对应时可跳过登录 UI：
# VITE_AUTH_DISABLED=1
```

说明：

- `GOOGLE_API_KEY` 可从 [Google AI Studio](https://aistudio.google.com/app/apikey) 获取
- 使用 `GOOGLE_GENAI_USE_VERTEXAI=1` 时，Cloud Run 上主要通过 Service Account ADC 访问 Vertex AI，通常可不配置 API Key
- `BIGQUERY_CAPTIONING_MODEL` 请使用 `gemini-2.5-flash`（`gemini-2.0-flash` 已不被 BigQuery remote model 支持）
- Cloud Run 通过 ADC 验证 Firebase ID Token 并读写 Firestore；确保运行 SA 具备 Firebase Admin / Cloud Datastore User 权限
- 首个管理员：登录后在 Firestore `users/{uid}` 将 `role` 设为 `admin`
- 角色分配（升/降管理员）需 `super_admin`；封禁/解封 `admin` 与 `super_admin` 均可，在管理后台「用户」Tab 操作
- 作品库按用户隔离：`library/users/{uid}/images|videos/...`；历史匿名 GCS 对象对普通用户不可见
- **大陆网络**：完整清单见 [docs/MAINLAND_ACCESS_DESIGN.md](docs/MAINLAND_ACCESS_DESIGN.md)（`AUTH_CLIENT_MODE=proxy`、`LIBRARY_USE_API_PROXY=1`、自定义域名、字体已自托管）

---

## 第五步：初始化 MET RAG（一次性）

在本地或 Cloud Shell 执行（**不属于 Cloud Run 运行时步骤**）：

```bash
# 安装依赖（若尚未安装）
uv python install 3.11.11
uv venv --python 3.11.11
source .venv/bin/activate
uv sync
uv pip install -e .

# 初始化 BigQuery 数据集、连接、向量索引
ai-fashion-house setup-rag
```

若自动初始化失败，可使用 `scripts/setup_rag.sql` 手动执行。

---

## 第六步：创建 Service Account 与 IAM

```bash
export SA=ai-fashion-house-sa@${PROJECT_ID}.iam.gserviceaccount.com

gcloud iam service-accounts create ai-fashion-house-sa \
  --display-name="Atelier AI"

# Vertex AI（Gemini / Imagen / Veo）
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$SA" \
  --role="roles/aiplatform.user"

# BigQuery RAG 查询
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$SA" \
  --role="roles/bigquery.dataViewer"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$SA" \
  --role="roles/bigquery.jobUser"

# GCS 媒体桶读写
gsutil iam ch serviceAccount:$SA:objectAdmin gs://$BUCKET_NAME

# Firestore（用户资料 / 审计 / 反馈）
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$SA" \
  --role="roles/datastore.user"
```

Cloud Run 通过 Workload Identity 自动注入 Service Account 凭证，容器内无需挂载 `credentials.json`。

---

## 第七步：部署前确认

### 7.1 SSE / API（无需改 URL）

实时通信已改为 **REST 启动作业 + SSE 订阅**（见 [docs/SSE_MIGRATION_EVALUATION.md](docs/SSE_MIGRATION_EVALUATION.md)）。前端 [`AgentStreamContext`](../ui/src/contexts/AgentStreamContext/index.jsx) 通过同域 `fetch('/api/...')` 与 `fetchEventSource` 访问 API，**部署前无需**再改 WebSocket 地址。

侧边栏 **API connected** 依赖 `GET /api/` 返回 200；若按钮灰色，先确认后端与 `/api/` 健康检查。

### 7.2 Uvicorn Workers（必须）

`InMemoryRunner` 的 session 仅存于单进程内存。Cloud Run 启动时必须使用 **1 个 worker**：

```bash
ai-fashion-house start --host 0.0.0.0 --port ${PORT:-8080} --workers 1
```

不要使用 CLI 默认的 `(cpu_count * 2) + 1` workers。

---

## 第八步：Docker 镜像

仓库需包含 `Dockerfile` 与 `.dockerignore`。推荐多阶段构建：

### Dockerfile

与仓库根目录 [`Dockerfile`](../Dockerfile) 一致（多阶段：`yarn build` UI + `uv sync` Python）：

```dockerfile
# Stage 1: Build React UI
FROM node:20-slim AS ui-build
WORKDIR /app/ui
COPY ui/package.json ui/yarn.lock ./
RUN corepack enable && yarn install --frozen-lockfile
COPY ui/ ./
RUN yarn build

# Stage 2: Python runtime
FROM python:3.11-slim
WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src/ ./src/
COPY --from=ui-build /app/src/ai_fashion_house/web/static ./src/ai_fashion_house/web/static/

RUN pip install --no-cache-dir uv \
  && uv sync --frozen \
  && uv pip install -e .

ENV PATH="/app/.venv/bin:$PATH"
ENV PORT=8080
EXPOSE 8080

CMD ["sh", "-c", "ai-fashion-house start --host 0.0.0.0 --port ${PORT} --workers 1"]
```

### .dockerignore

```
.venv
__pycache__
*.pyc
.env
.git
outputs/
ui/node_modules
.cursor
.idea
```

### 本地验证镜像

```bash
docker build -t ai-fashion-house:local .
docker run --rm -p 8080:8080 \
  --env-file .env \
  ai-fashion-house:local
```

访问 http://localhost:8080 验证 UI 与 API。

---

## 第九步：部署到 Cloud Run

### 方式 A：`gcloud run deploy --source`（最简单）

Cloud Build 自动构建镜像并部署：

```bash
gcloud run deploy ai-fashion-house \
  --source . \
  --region $REGION \
  --service-account $SA \
  --allow-unauthenticated \
  --timeout 3600 \
  --memory 2Gi \
  --cpu 2 \
  --min-instances 0 \
  --max-instances 3 \
  --session-affinity \
  --set-env-vars "\
GOOGLE_GENAI_USE_VERTEXAI=1,\
GOOGLE_CLOUD_PROJECT=$PROJECT_ID,\
GOOGLE_CLOUD_LOCATION=$REGION,\
BIGQUERY_DATASET_ID=met_data,\
BIGQUERY_CONNECTION_ID=met_data_conn,\
BIGQUERY_REGION=US,\
BIGQUERY_EMBEDDINGS_MODEL_ID=embeddings_model,\
BIGQUERY_EMBEDDINGS_MODEL=text-embedding-005,\
BIGQUERY_CAPTIONING_MODEL_ID=gemini_model,\
BIGQUERY_CAPTIONING_MODEL=gemini-2.5-flash,\
BIGQUERY_TABLE_ID=fashion_ai_met,\
BIGQUERY_VECTOR_INDEX_ID=met_data_index,\
VEO2_MODEL_ID=veo-3.0-generate-preview,\
IMAGEN_MODEL_ID=gemini-2.5-flash-image,\
MEDIA_FILES_BUCKET_GCS_URI=gs://$BUCKET_NAME" \
  --project $PROJECT_ID
```

### 方式 B：Artifact Registry + 手动推送

```bash
# 创建镜像仓库
gcloud artifacts repositories create ai-fashion-house \
  --repository-format=docker \
  --location=$REGION \
  --project=$PROJECT_ID

# 配置 Docker 认证
gcloud auth configure-docker ${REGION}-docker.pkg.dev

# 构建并推送
export IMAGE=${REGION}-docker.pkg.dev/${PROJECT_ID}/ai-fashion-house/app:latest
docker build -t $IMAGE .
docker push $IMAGE

# 部署
gcloud run deploy ai-fashion-house \
  --image $IMAGE \
  --region $REGION \
  --service-account $SA \
  --allow-unauthenticated \
  --timeout 3600 \
  --memory 2Gi \
  --cpu 2 \
  --session-affinity \
  --set-env-vars "..." \
  --project $PROJECT_ID
```

### Cloud Run 关键参数

| 参数 | 建议值 | 说明 |
|------|--------|------|
| `--timeout` | `3600` | Veo 轮询 + 全流水线可达数分钟（Cloud Run 最大值） |
| `--workers` | 容器内 `1` | `InMemoryRunner` 不跨进程共享状态 |
| `--memory` | `2Gi` 或更高 | pandas、PIL、大体积 Base64 artifact |
| `--cpu` | `2` | Agent 并行与图像处理 |
| `--session-affinity` | 开启 | **SSE 必须**（多实例时 POST 创建 job 与 GET 订阅须同一实例；内存 Job Registry） |
| `--min-instances` | `0` 或 `1` | `0` 省成本；`1` 减少冷启动 |

---

## 第十步：环境变量与密钥管理

**不要将 `.env` 打入 Docker 镜像。**

| 类型 | 管理方式 |
|------|----------|
| 非敏感配置 | `--set-env-vars`（项目 ID、区域、BigQuery 表名、模型 ID 等） |
| 敏感密钥 | Secret Manager + `--set-secrets` |

Secret Manager 示例：

```bash
# 创建密钥（若使用 API Key 模式）
echo -n "<your-api-key>" | gcloud secrets create google-api-key \
  --data-file=- --project=$PROJECT_ID

# 授予 SA 读取权限
gcloud secrets add-iam-policy-binding google-api-key \
  --member="serviceAccount:$SA" \
  --role="roles/secretmanager.secretAccessor" \
  --project=$PROJECT_ID

# 部署时引用
gcloud run deploy ai-fashion-house \
  --set-secrets "GOOGLE_API_KEY=google-api-key:latest" \
  ...
```

---

## 第十一步：验证部署

部署完成后，记录服务 URL（形如 `https://ai-fashion-house-xxxxx-uc.a.run.app`）。

```bash
export SERVICE_URL=$(gcloud run services describe ai-fashion-house \
  --region $REGION --format='value(status.url)')
echo $SERVICE_URL
```

验证清单：

1. **健康检查**
   ```bash
   curl -s "$SERVICE_URL/api/"
   ```
   期望：`{"message":"Atelier AI API is running!"}`

2. **UI 页面** — 浏览器打开 `$SERVICE_URL`，侧边栏显示 **API connected**

3. **Workflow API** — 工作流路由已注册（空 body 应返回 422，而非 404）：
   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' -X POST "$SERVICE_URL/api/workflows/start-design" \
     -H 'Content-Type: application/json' -d '{}'
   ```
   期望：`422`（缺少 prompt）

4. **完整流水线** — 在 Design Studio 提交 prompt，观察 Agents Log、Media Gallery

5. **日志** — 无权限错误：
   ```bash
   gcloud run services logs read ai-fashion-house --region $REGION --limit 50
   ```

---

## 第十二步：自定义域名（可选）

```bash
gcloud run domain-mappings create \
  --service ai-fashion-house \
  --domain fashion.example.com \
  --region $REGION
```

按控制台提示配置 DNS。Cloud Run 自动提供 TLS 证书；HTTPS 下同域 SSE 无需额外配置。

---

## 第十三步：CI/CD（可选）

### 13.0 提交自动测试（Test CI）

仓库已包含 [`.github/workflows/test.yml`](../.github/workflows/test.yml)，在 **每次 push / pull_request** 时自动运行：

| Job | 内容 |
|-----|------|
| Backend (pytest) | `uv sync --frozen --group dev` → `uv run pytest tests/` |
| Frontend (lint & build) | `ui/` 下 `yarn lint` + `yarn build` |

无需 GCP secrets。建议在 GitHub **Settings → Branches → Branch protection** 中勾选 **Require status checks**，选择 **Test / Backend** 与 **Test / Frontend**。

### 13.1 GitHub Actions 手动部署（推荐）

仓库已包含 [`.github/workflows/deploy-gcp.yml`](../.github/workflows/deploy-gcp.yml)，在 GitHub **Actions → Deploy to GCP (Cloud Run) → Run workflow** 手动触发，内部调用 `./scripts/deploy-gcp.sh`。

**一次性配置**

```bash
# 创建 github-actions-deploy SA + Workload Identity Federation（无需 JSON 密钥）
./scripts/setup-github-actions-sa.sh
```

若项目启用了 `iam.disableServiceAccountKeyCreation` 组织策略，必须使用此 OIDC 方式（脚本已默认采用）。

在 GitHub 仓库 **Settings → Secrets and variables → Actions** 添加：

| Secret | 说明 |
|--------|------|
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | 脚本输出的 Provider 资源名 |
| `GCP_SERVICE_ACCOUNT` | 脚本输出的部署 SA 邮箱 |
| `GCP_ENV_FILE` | 本地 `.env` 全文（与本地 `./scripts/deploy-gcp.sh` 相同） |

**工作流参数**

| 参数 | 说明 |
|------|------|
| `full`（默认） | 构建镜像 + 部署 + 健康检查 |
| `build` | 仅 Cloud Build |
| `deploy` | 仅部署已有镜像（改 env 后可用） |
| `skip_verify` | 跳过 `/api/` 健康检查 |

**GitHub Actions 构建日志无法流式输出**

若 Actions 报错 `gcloud builds submit` / `This tool can only stream logs...`（常见于 VPC-SC 或日志桶权限），构建可能已创建但 CLI 因无法读默认 logs bucket 而退出。`deploy-gcp.sh` 在 CI 环境已改为 `--async --suppress-logs` 并轮询构建状态。若仍失败，在 Cloud Console 打开日志链接查看真实构建错误；可选为部署 SA 补 `roles/logging.viewer`（`setup-github-actions-sa.sh` 已包含）。

### 13.2 Cloud Build 触发器（push 自动部署）

使用 Cloud Build 在 push 时自动构建并部署。在项目根目录创建 `cloudbuild.yaml`：

```yaml
steps:
  - name: gcr.io/cloud-builders/docker
    args:
      - build
      - -t
      - ${_REGION}-docker.pkg.dev/$PROJECT_ID/ai-fashion-house/app:$SHORT_SHA
      - .

  - name: gcr.io/cloud-builders/docker
    args:
      - push
      - ${_REGION}-docker.pkg.dev/$PROJECT_ID/ai-fashion-house/app:$SHORT_SHA

  - name: gcr.io/google.com/cloudsdktool/cloud-sdk
    entrypoint: gcloud
    args:
      - run
      - deploy
      - ai-fashion-house
      - --image=${_REGION}-docker.pkg.dev/$PROJECT_ID/ai-fashion-house/app:$SHORT_SHA
      - --region=${_REGION}
      - --service-account=${_SA}
      - --timeout=3600
      - --memory=2Gi
      - --cpu=2
      - --session-affinity

substitutions:
  _REGION: us-central1
  _SA: ai-fashion-house-sa@${PROJECT_ID}.iam.gserviceaccount.com

images:
  - ${_REGION}-docker.pkg.dev/$PROJECT_ID/ai-fashion-house/app:$SHORT_SHA
```

创建触发器：

```bash
gcloud builds triggers create github \
  --name=deploy-ai-fashion-house \
  --repo-name=ai-fashion-house \
  --repo-owner=<your-github-org> \
  --branch-pattern="^main$" \
  --build-config=cloudbuild.yaml
```

---

## 本地开发 vs GCP 生产对照

| 本地 | GCP 生产 |
|------|----------|
| `ai-fashion-house start --reload` | Cloud Run 容器 CMD |
| `cd ui && npm run dev`（:5173，Vite 代理 `/api`） | `yarn build` 嵌入 static |
| `POST /api/workflows/*` + SSE `/api/jobs/{id}/events` | 同域，无需 WS URL |
| `.env` 文件 | Cloud Run 环境变量 / Secret Manager |
| `gcloud auth application-default login` | Service Account Workload Identity |

---

## 故障排查

| 现象 | 可能原因 | 处理 |
|------|----------|------|
| Start Design 按钮灰色 | API 健康检查失败 | 确认 `$SERVICE_URL/api/` 返回 200；后端日志无崩溃 |
| SSE 无事件 / job 404 | 多实例未粘滞 | 开启 `--session-affinity`；或 `max-instances=1` 排查 |
| `Cloud AI API is not enabled` | Vertex AI API 未启用 | 执行第二步 `gcloud services enable` |
| BigQuery 权限错误 | SA 缺少角色 | 检查 `bigquery.dataViewer` / `bigquery.jobUser` |
| GCS 写入失败 | SA 无桶权限 | `gsutil iam ch serviceAccount:$SA:objectAdmin gs://...` |
| 请求超时 | Cloud Run timeout 过短 | 设置 `--timeout 3600` |
| Session 状态异常 | 多 worker | 确保 `--workers 1` |
| `gemini-2.0-flash was not found` |  caption 模型过旧 | 设置 `BIGQUERY_CAPTIONING_MODEL=gemini-2.5-flash` |
| 冷启动慢 | min-instances=0 | 可设 `--min-instances 1`（增加固定成本） |
| GitHub Actions `gcloud builds submit` exit 1 | 无法流式读 Cloud Build 默认日志桶 | CI 已用 async+轮询；Console 查看 build 详情；补 `logging.viewer` |

---

## 成本与运维提示

| 组件 | 计费要点 |
|------|----------|
| Cloud Run | 请求数、CPU/内存时长、最小实例数 |
| BigQuery | RAG 向量查询按扫描数据量 |
| Vertex AI | Gemini token、Imagen 出图、Veo 出视频 |
| GCS | 存储容量与出站流量 |
| Artifact Registry | 镜像存储 |

详细开发测试成本分析、单次工作流估算与降本建议见 **[docs/GCP_COST_ANALYSIS.md](docs/GCP_COST_ANALYSIS.md)**。

运维注意：

- 容器重启后内存 Job Registry 与 `InMemoryRunner` session 丢失，用户需重新提交任务
- 视频等大文件经 SSE JSON Base64 传输，高并发时建议改为 GCS Signed URL（见 SSE 评估文档 Phase 5）
- `veo.py` 使用 `time.sleep(20)` 阻塞轮询，高负载时可改为 `asyncio.sleep`

---

## 相关文件

| 文件 | 说明 |
|------|------|
| `README.md` | 本地安装与开发说明 |
| `src/ai_fashion_house/web/api.py` | REST workflows + SSE job 流 |
| `src/ai_fashion_house/web/workflows.py` | 各 workflow 业务逻辑 |
| `src/ai_fashion_house/web/app.py` | FastAPI 应用挂载 |
| `ui/vite.config.js` | 前端构建与 dev 代理 `/api` |
| `ui/src/contexts/AgentStreamContext/index.jsx` | SSE 客户端封装 |
| `scripts/deploy-gcp.sh` | 一键构建 / 部署 / 验证 |
| `scripts/setup_rag.sql` | RAG 手动初始化 SQL |
