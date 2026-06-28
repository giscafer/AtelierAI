# GCP 开发测试成本分析

> 本文档说明 **Atelier AI（ai-fashion-house）** 在 Google Cloud 上的计费触点、各工作流单次成本估算，以及开发测试阶段费用偏高的原因与降本建议。
>
> 定价参考日期：**2026 年 6 月**。实际账单以 [GCP Billing Console](https://console.cloud.google.com/billing) 为准。

---

## 1. 背景与结论

### 1.1 问题

开发测试不到一天，GCP 账单约 **$45**。该项目在本地开发与 Cloud Run 部署环境下，**共用同一 GCP 项目的 Vertex AI / BigQuery / GCS 账单**（当 `GOOGLE_GENAI_USE_VERTEXAI=1` 时）。

### 1.2 根因摘要

本项目是 **「每次用户操作 = 多轮 Gemini Agent + 可选出图 + 可选 Veo 视频」** 架构，且：

- **无 dry-run / mock 模式**，所有测试均产生真实 API 调用
- **无结果缓存**，相同 prompt 重复提交会重复计费
- **`setup-rag` 为一次性批量任务**，会对 MET 馆藏数千条记录调用 Gemini 生成 caption + embedding
- **Veo 3 按秒计费**，默认 8 秒/条，单价约 $0.40/秒
- 图片 429 限流时最多 **3 次重试**；视频 400 错误会 **整单重跑**

若一天内执行了：`setup-rag`、多次 Start Design、Lace Visual、Veo 视频、三视图、`main.py` 批量测试、多次 Cloud Run 部署，**$40–60 属于合理区间**。

### 1.3 费用构成估算（全功能冒烟测试日）

| 费用来源 | 估算区间 | 主要依据 |
|---------|---------|---------|
| **`setup-rag` 批量 RAG 初始化** | **$15–35** | `create_rag.py` 全表 `ML.GENERATE_TEXT` + `ML.GENERATE_TEXT_EMBEDDING` |
| **Veo 3 视频生成** | **$10–25** | `veo-3.0-generate-preview`，8 秒 × $0.40/秒 ≈ **$3.20/条**；400 错误时双倍 |
| **Gemini 2.5 Flash 多 Agent 编排** | **$5–12** | Start Design / Lace / 三视图 / `main.py` 各 8–15+ 次 Flash 调用 |
| **Gemini 2.5 Flash Image 出图** | **$2–5** | 约 **$0.039/张**；Lace 2 张/次、三视图 2 张/次 |
| **Cloud Build + Cloud Run** | **$1–5** | 多次镜像构建；Veo 轮询期间 2 vCPU / 2Gi 实例持续运行 |
| **BigQuery 向量检索 + GCS** | **<$2** | 每次 Start Design 的 embedding + vector search |

**合计：约 $33–84**；在中等测试强度下 **~$45** 与上述分布一致。

---

## 2. GCP 服务架构

```mermaid
flowchart TD
    browser[Browser / 开发者]
    localDev[本地 FastAPI\nai-fashion-house start]
    cloudRun[Cloud Run\n2 vCPU / 2Gi]
    adk[ADK Agent 编排]
    bq[BigQuery\nMET RAG 向量检索]
    gcs[GCS 媒体桶]
    vertex[Vertex AI\nGemini / Imagen / Veo]

    browser --> localDev
    browser --> cloudRun
    localDev --> adk
    cloudRun --> adk
    adk --> bq
    adk --> gcs
    adk --> vertex
    bq --> vertex
```

| GCP 服务 | 用途 | 部署/触发方式 |
|---------|------|--------------|
| **Cloud Run** | 托管 Web UI + WebSocket API | `scripts/deploy-gcp.sh` |
| **Cloud Build** | 构建 Docker 镜像 | `gcloud builds submit`（deploy 脚本内） |
| **Artifact Registry** | 镜像存储 | 每次 deploy 推送新 tag |
| **Vertex AI** | Gemini 文本/视觉、Flash Image 出图、Veo 出视频 | `genai_client.py`，`GOOGLE_GENAI_USE_VERTEXAI=1` |
| **BigQuery** | RAG 向量检索；`setup-rag` 批量 ML 任务 | `met_rag_agent/tools.py`、`create_rag.py` |
| **GCS** | 生成图片/视频、作品库、上传参考图 | `gcp_utils.py`、`library.py` |

本地开发与 Cloud Run **调用相同的 Vertex / BigQuery / GCS 资源**，费用计入同一 GCP 项目。

---

## 3. 官方定价参考

以下单价来自 [Vertex AI Generative AI pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing) 及 [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)（2026 年 6 月）。区域、模型版本、Batch API 等可能导致差异。

### 3.1 Gemini 2.5 Flash（文本 / 视觉 / Agent）

| 项目 | 单价（USD） |
|------|------------|
| 输入（text / image / video） | $0.30 / 1M tokens |
| 文本输出 | $2.50 / 1M tokens |

单次 Start Design 约 8–15 轮 Agent 调用，含 RAG 增强、年份提取、Google Search 合成等，token 量随 prompt 长度变化，**粗估 $0.05–0.25/次**。

### 3.2 Gemini 2.5 Flash Image（出图）

| 项目 | 单价（USD） |
|------|------------|
| 输入（text / image） | $0.30 / 1M tokens |
| 图片输出 | $30 / 1M tokens（约 **1290 tokens/张 ≈ $0.039/张**） |

环境变量 `IMAGEN_MODEL_ID` 默认为 `gemini-2.5-flash-image`（见 `genai_client.py`）。

### 3.3 Veo 3（视频）

| 模型 | 单价（USD） | 8 秒视频估算 |
|------|------------|-------------|
| Veo 3 Standard（如 `veo-3.0-generate-preview`） | **$0.40 / 秒** | **≈ $3.20 / 条** |
| Veo 3 Fast | $0.15 / 秒 | ≈ $1.20 / 条 |

代码默认：`VEO2_MODEL_ID=veo-3.0-generate-preview`，`duration_seconds=8`（见 `genai_client.py`）。

> **注意：** 400 错误触发 text-to-video 重试时，可能产生 **第二条完整 Veo 账单**（见 `lace_visual_agent/tools.py`）。

### 3.4 BigQuery ML Remote Model

`setup-rag` 与运行时 RAG 通过 BigQuery `ML.GENERATE_TEXT` / `ML.GENERATE_TEXT_EMBEDDING` 调用 Vertex 上的 remote model，费用包含：

- **Remote model 推理**（按底层 Gemini / embedding 模型计费）
- **BigQuery 查询处理**（扫描数据量）

Caption 模型：`gemini-2.5-flash`；Embedding 模型：`text-embedding-005`。

### 3.5 基础设施（相对 AI 费用通常较小）

| 组件 | 计费要点 |
|------|---------|
| Cloud Run | 请求数、CPU/内存 **活跃时长**、`min-instances` |
| Cloud Build | 构建分钟数（每日前 120 分钟免费） |
| GCS | 存储 + 出站流量 |
| Artifact Registry | 镜像存储 |

Cloud Run 默认（`scripts/deploy-gcp.sh`）：**2 vCPU、2Gi、timeout 3600s、min-instances=0**。Veo 生成期间同步轮询会 **长时间占用实例**，产生额外 Cloud Run 费用。

---

## 4. 代码中的计费触点

所有生成式 API 经 **`src/ai_fashion_house/utils/genai_client.py`** 统一路由：

| 能力 | 默认模型 | 环境变量 |
|------|---------|---------|
| 文本 / 视觉 | `gemini-2.5-flash` | — |
| 出图 | `gemini-2.5-flash-image` | `IMAGEN_MODEL_ID` |
| 出视频 | `veo-3.0-generate-preview` | `VEO2_MODEL_ID` |

关键行为：

- **图片 429 重试**：`IMAGE_GEN_MAX_RETRIES` 默认 **3**，退避 `IMAGE_GEN_RETRY_DELAY_SEC` 默认 5s → 最坏情况 **3× 出图费用**
- **视频轮询**：`wait_for_operation()` 每 **20 秒** 调用 `operations.get`，阻塞 worker / Cloud Run 实例直至完成
- **Vertex 模式**：`GOOGLE_GENAI_USE_VERTEXAI=1` 时本地与云端均走 Vertex 计费

---

## 5. 各工作流单次 API 调用与成本

### 5.1 Start Design（开始设计）

**入口：** `ui` → WebSocket `start_design` → `marketing_agent`

**流水线：**

```
marketing_agent (Flash, 多轮 ReAct)
  └─ fashion_design_agent (SequentialAgent)
       ├─ research_agent (ParallelAgent)
       │    ├─ met_rag_agent → retrieve_met_images
       │    └─ search_agent → google_search
       └─ prompt_writer_agent (Flash)
  └─ generate_image → 1 张图
  └─ 社交媒体文案 (Flash)
```

| 类型 | 次数（约） | 单次成本粗估 |
|------|-----------|-------------|
| Gemini Flash（Agent 编排 + RAG 工具内调用） | 8–15 | $0.05–0.20 合计 |
| BigQuery embedding + vector search | 1 | <$0.01 |
| Google Search Grounding | 1+ | 含在 Gemini 账单 |
| Gemini Flash Image | 1 | ~$0.039 |

**Marketing Agent 明确禁用视频**（`marketing_agent/prompts.py`）。

**单次 Start Design 粗估：~$0.10–0.30**（不含重复重试）。

---

### 5.2 Lace Visual（蕾丝视觉）

**入口：** WebSocket `start_lace_visual` / `lace_visual_video`

| 步骤 | API | 次数 |
|------|-----|------|
| 蕾丝分析 | Gemini Flash 视觉 | 1 |
| 成衣图生成 | Flash Image | **2**（`GARMENT_IMAGE_COUNT=2`） |
| 场景视频（可选） | Veo 3 | **1–2**（400 时重试） |

**单次 Lace（含视频）粗估：**

- 图片：2 × $0.039 + 视觉分析 ≈ **$0.10**
- 视频：$3.20–6.40（含重试）

---

### 5.3 Garment Three View（三视图）

**入口：** WebSocket `start_garment_three_view`

- **2 次** `generate_image_from_prompt`（正面 + 三视图；第二次带 2 个 reference URI）
- **粗估：~$0.08–0.12/次**（含 reference 多模态输入 token）

---

### 5.4 作品库视频（Library Video）

**入口：** WebSocket `library_generate_video` → `run_video_from_gcs_uri`

- **1–2 次 Veo**（与 Lace 视频相同的 400 fallback）
- **粗估：$3.20–6.40/次**

---

### 5.5 setup-rag（一次性 RAG 初始化）

**命令：** `ai-fashion-house setup-rag`  
**实现：** `src/ai_fashion_house/create_rag.py`

执行步骤：

1. 创建 BigQuery dataset / connection / remote models
2. **`ML.GENERATE_TEXT`**：对 MET 符合条件的每条 dress 记录生成 caption（含图片 URL + 最多 500 output tokens）
3. 格式化 caption 表
4. **`ML.GENERATE_TEXT_EMBEDDING`**：对全表 caption 生成 embedding

**这是开发阶段最容易被低估的单次费用**，通常 **高于数十次 UI 点击的总和**。

#### 5.5.1 统计将被处理的行数（运行 setup-rag 前建议执行）

在 BigQuery Console 或 `bq query` 中运行以下 SQL（与 `create_rag.py` 中 `create_gemini_captions_table` 的筛选条件一致）：

```sql
-- 统计 setup-rag 将处理的 MET dress 行数（与 create_rag.py 一致）
SELECT COUNT(*) AS dress_count
FROM (
  SELECT objects.object_id
  FROM (
    SELECT
      *,
      ROW_NUMBER() OVER (PARTITION BY object_id ORDER BY gcs_url) AS rn
    FROM `bigquery-public-data.the_met.images`
    WHERE original_image_url IS NOT NULL
      AND gcs_url IS NOT NULL
  ) AS images
  JOIN `bigquery-public-data.the_met.objects` AS objects
    ON images.object_id = objects.object_id
  WHERE images.rn = 1
    AND objects.department = "Costume Institute"
    AND objects.is_public_domain = TRUE
    AND (
      LOWER(objects.object_name) LIKE "%dress%"
      OR LOWER(objects.object_name) LIKE "%evening dress%"
    )
);
```

可选：查看样本与分布：

```sql
SELECT
  COUNT(*) AS dress_count,
  COUNT(DISTINCT object_id) AS unique_objects
FROM (
  -- 同上子查询
  SELECT objects.object_id, objects.object_name, images.gcs_url
  FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY object_id ORDER BY gcs_url) AS rn
    FROM `bigquery-public-data.the_met.images`
    WHERE original_image_url IS NOT NULL AND gcs_url IS NOT NULL
  ) AS images
  JOIN `bigquery-public-data.the_met.objects` AS objects
    ON images.object_id = objects.object_id
  WHERE images.rn = 1
    AND objects.department = "Costume Institute"
    AND objects.is_public_domain = TRUE
    AND (
      LOWER(objects.object_name) LIKE "%dress%"
      OR LOWER(objects.object_name) LIKE "%evening dress%"
    )
);
```

#### 5.5.2 setup-rag 费用估算公式

设 `N = dress_count`（上式查询结果）：

| 步骤 | 调用量 | 单行/单次粗估 | 合计粗估 |
|------|--------|--------------|---------|
| Caption（`ML.GENERATE_TEXT` + 图片 URL） | N | $0.02–0.05 | **N × $0.03 ≈ $0.03N** |
| Embedding（`ML.GENERATE_TEXT_EMBEDDING`） | N | $0.001–0.005 | **N × $0.002 ≈ $0.002N** |

**示例：**

| N（dress 行数） | Caption 估算 | Embedding 估算 | setup-rag 合计粗估 |
|----------------|-------------|----------------|-------------------|
| 300 | ~$9 | ~$0.6 | **~$10** |
| 600 | ~$18 | ~$1.2 | **~$19** |
| 1,000 | ~$30 | ~$2 | **~$32** |
| 1,500 | ~$45 | ~$3 | **~$48** |

> 实际费用取决于 caption 长度、图片 token 化、BigQuery 扫描量。**每个 GCP 项目只需成功运行一次**；重复 `CREATE OR REPLACE TABLE` 会 **重新全量计费**。

---

### 5.6 main.py 批量测试

**文件：** 项目根目录 `main.py`

对 **5 条固定 prompt** 依次调用 `fashion_design_agent`（含 MET RAG + Search，**不出图**）：

- 约 5 × (8–12 Flash + 1 embedding + search) ≈ **$0.50–2.00**（视 token 量）

---

### 5.7 单次操作成本速查表

| 操作 | 主要 API | 粗估 USD/次 |
|------|---------|------------|
| Start Design | Flash ×8–15 + 1 图 + RAG | $0.10–0.30 |
| Lace Visual（仅图） | 1 视觉 + 2 图 | $0.08–0.15 |
| Lace / 作品库视频 | 1–2 × Veo 8s | $3.20–6.40 |
| Garment Three View | 2 图 | $0.08–0.12 |
| setup-rag | N × (caption + embed) | **$10–50+**（一次性） |
| main.py（整脚本） | 5 × research pipeline | $0.50–2.00 |
| deploy-gcp.sh（单次） | Cloud Build + 镜像存储 | $0.50–2.00 |

**自定义估算公式（开发日）：**

```
总费用 ≈ setup_rag(N)
       + start_design_count × $0.20
       + lace_image_count × $0.12
       + video_count × $3.20 × (1 + retry_rate)
       + three_view_count × $0.10
       + deploy_count × $1.00
       + cloud_run_veo_minutes × $0.01
```

其中 `retry_rate` 在 Veo 400 fallback 频繁时接近 0.5–1.0。

---

## 6. 场景复盘：为何一天约 $45

以下对照 **已确认的开发测试操作**（setup-rag、Start Design、Lace、Veo、三视图、main.py、多次 deploy、本地 + Cloud Run）：

| 操作 | 假设次数 | 估算费用 |
|------|---------|---------|
| setup-rag（N≈600–800） | 1 | **$18–25** |
| Veo 视频（Lace + 作品库，部分 400 重试） | 4–6 条 | **$13–20** |
| Start Design | 8–12 次 | **$1.5–3.5** |
| Lace Visual（仅图） | 3–5 次 | **$0.5–1** |
| Garment Three View | 2–3 次 | **$0.2–0.4** |
| main.py | 1 次 | **$0.5–2** |
| Cloud Build × deploy | 2–4 次 | **$1–4** |
| Cloud Run（Veo 轮询 + 测试） | — | **$1–3** |
| BigQuery 运行时 RAG 查询 | — | **<$1** |
| **合计** | | **≈ $36–59** |

**中位数约 $45**，与账单一致。

**费用放大因素（代码层面）：**

1. **无缓存** — 相同 prompt 重复点击全额计费  
2. **图片 429 三重试** — `IMAGE_GEN_MAX_RETRIES=3`  
3. **Veo 400 整单重跑** — image-to-video 失败后再跑 text-to-video  
4. **Start Design 并行 RAG + Search** — 无法只跑其一  
5. **本地 + Cloud Run 双环境** — 同一项目，重复测试双倍 API  
6. **重复 deploy** — 每次完整 Cloud Build  

---

## 7. 如何在 GCP Console 核对真实账单

### 7.1 按服务查看

1. 打开 [Billing → Reports](https://console.cloud.google.com/billing/reports)
2. 时间范围选 **开发测试当天**
3. **Group by → Service**，关注：
   - **Vertex AI Platform**（Gemini、Imagen、Veo 主体）
   - **BigQuery**
   - **Cloud Run**
   - **Cloud Build**
   - **Cloud Storage**

### 7.2 按 SKU 细分（定位 Veo / Gemini）

1. 在同一 Reports 页面 **Group by → SKU**
2. 搜索关键词：`Veo`、`Gemini`、`Generative`、`Embedding`、`BigQuery ML`

### 7.3 按项目 / 标签

若仅有一个项目，全部费用即本项目。多项目时 filter **Project = 你的 GOOGLE_CLOUD_PROJECT**。

### 7.4 对照检查清单

| 若 SKU/服务偏高 | 可能对应操作 |
|----------------|-------------|
| BigQuery ML + 某日单次尖峰 | `setup-rag` |
| Vertex AI Video / Veo | Lace 视频、作品库视频 |
| Vertex AI Gemini 持续中等流量 | Start Design、Lace、main.py |
| Vertex AI Image | 各工作流出图 + 429 重试 |
| Cloud Build 尖峰 | 多次 `deploy-gcp.sh` |
| Cloud Run 与 Veo 时间重叠 | 视频轮询占用实例 |

### 7.5 导出明细

Billing → **Cost table** → Export to BigQuery / CSV，便于按小时对齐操作日志。

---

## 8. 降本建议（按优先级）

### 8.1 立即生效（无需改代码）

| 措施 | 说明 |
|------|------|
| **不要重复跑 setup-rag** | 每个项目成功一次即可；重复会 `CREATE OR REPLACE` 全量重算 |
| **开发用独立 GCP 项目** | 与生产隔离，便于设预算上限 |
| **设 Budget Alert** | 见第 9 节 |
| **本地开发为主，少 deploy** | Cloud Build + 长 timeout Cloud Run 有额外成本 |
| **开发期少测视频** | 每条 Veo ≈ $3.20+，是 UI 点击中最贵单项 |
| **`GOOGLE_CLOUD_IMAGE_LOCATION=us-east4`** | 降低 `us-central1` 出图 429，减少 3× 重试（见 README） |
| **`IMAGE_GEN_MAX_RETRIES=1`** | 开发期接受失败，避免 429 三倍计费 |

### 8.2 环境变量调优

```bash
# .env 开发建议
GOOGLE_CLOUD_IMAGE_LOCATION=us-east4
IMAGE_GEN_MAX_RETRIES=1
IMAGE_GEN_RETRY_DELAY_SEC=2

# 若需视频且可接受质量/速度权衡，可评估 Fast 模型（需自行验证可用性）
# VEO2_MODEL_ID=veo-3.0-fast-generate-preview
```

Cloud Run 部署保持（`scripts/deploy-gcp.sh` 默认即可）：

```bash
GCP_MIN_INSTANCES=0    # 勿设为 1，除非生产需要低冷启动
```

### 8.3 工作流习惯

- Start Design / Lace **避免连续双击**（每次新建 session，无 dedup）
- 先用 **Start Design（无视频）** 验证 Agent，再单独测视频
- 不要随手运行 `python main.py`（5 条完整 research pipeline）
- `setup-rag` 前先用本文 **5.5.1 SQL** 查看 `dress_count`，心里有数再执行

### 8.4 可选代码改进（后续 PR）

| 改进 | 效果 |
|------|------|
| `DRY_RUN=1` 跳过 Vertex 调用 | 开发 UI/流程零 AI 费用 |
| 开发模式禁用视频按钮 | 防止误点 Veo |
| Prompt / 结果缓存 | 相同输入不重复计费 |
| Veo 改用 `asyncio.sleep` + 更短 `duration_seconds` | 降低 Cloud Run 占用 |
| 429 重试改为指数退避 + 上限 1（dev profile） | 减少放大倍数 |

---

## 9. GCP Budget Alert 示例

将 `BILLING_ACCOUNT_ID`、`PROJECT_ID` 替换为实际值：

```bash
# 查看 billing account
gcloud billing accounts list

# 创建 $20/月预算，50%/90%/100% 告警
gcloud billing budgets create \
  --billing-account=BILLING_ACCOUNT_ID \
  --display-name="ai-fashion-house-dev" \
  --budget-amount=20USD \
  --threshold-rule=percent=0.5 \
  --threshold-rule=percent=0.9 \
  --threshold-rule=percent=1.0 \
  --filter-projects=projects/PROJECT_ID
```

也可在 Console：**Billing → Budgets & alerts → Create budget**。

---

## 10. 附录：环境变量与费用关系

### 10.1 认证与项目

| 变量 | 费用影响 |
|------|---------|
| `GOOGLE_GENAI_USE_VERTEXAI=1` | 走 Vertex 计费（Cloud Run 上为 ADC） |
| `GOOGLE_CLOUD_PROJECT` | 账单归属项目 |
| `GOOGLE_CLOUD_LOCATION` | Vertex / BQ 区域 |
| `GOOGLE_CLOUD_IMAGE_LOCATION` | 出图区域；影响 429 与配额 |
| `GOOGLE_API_KEY` | 未设 Vertex 时走 AI Studio 计费 |

### 10.2 模型与重试

| 变量 | 默认值 | 费用影响 |
|------|--------|---------|
| `IMAGEN_MODEL_ID` | `gemini-2.5-flash-image` | 出图单价 |
| `VEO2_MODEL_ID` | `veo-3.0-generate-preview` | 视频单价（Standard） |
| `IMAGE_GEN_MAX_RETRIES` | `3` | 429 时最多 3× 出图 |
| `IMAGE_GEN_RETRY_DELAY_SEC` | `5` | 重试等待（Cloud Run 占用） |

### 10.3 Cloud Run 部署（`scripts/deploy-gcp.sh`）

| 变量 | 默认值 | 费用影响 |
|------|--------|---------|
| `GCP_MIN_INSTANCES` | `0` | **0=空闲不计费；1=常驻实例** |
| `GCP_MAX_INSTANCES` | `3` | 并发上限 |
| `GCP_MEMORY` | `2Gi` | 内存-时长 |
| `GCP_CPU` | `2` | CPU-时长 |
| `GCP_TIMEOUT` | `3600` | 长任务（Veo）最大占用 |

### 10.4 BigQuery RAG

| 变量 | 用途 |
|------|------|
| `BIGQUERY_DATASET_ID` | RAG dataset |
| `BIGQUERY_CAPTIONING_MODEL` | setup-rag caption 模型（`gemini-2.5-flash`） |
| `BIGQUERY_EMBEDDINGS_MODEL` | embedding（`text-embedding-005`） |

### 10.5 GCS

| 变量 | 默认值 | 费用影响 |
|------|--------|---------|
| `MEDIA_FILES_BUCKET_GCS_URI` | 必填 | 所有媒体存储 |
| `LIBRARY_RETENTION_DAYS` | `30` | 作品库存储时长 |

---

## 11. 相关文件

| 文件 | 说明 |
|------|------|
| `src/ai_fashion_house/utils/genai_client.py` | 统一 GenAI 客户端、重试、Veo 轮询 |
| `src/ai_fashion_house/create_rag.py` | setup-rag 批量 ML 任务 |
| `src/ai_fashion_house/agents/met_rag_agent/tools.py` | 运行时 RAG 检索 |
| `src/ai_fashion_house/agents/lace_visual_agent/tools.py` | Lace 出图 + Veo 重试 |
| `scripts/deploy-gcp.sh` | Cloud Run 部署与资源默认值 |
| `DEPLOY.md` | GCP 部署指南 |
| `README.md` | 本地开发与 env 说明 |

---

## 12. 关键代码引用

Veo 默认 8 秒 + 阻塞轮询：

```308:343:src/ai_fashion_house/utils/genai_client.py
def generate_video_from_prompt(
    prompt: str,
    ...
    duration_seconds: int = 8,
    ...
    operation = genai.models.generate_videos(...)
    operation = wait_for_operation(operation, client=genai)
```

图片 429 最多 3 次重试：

```162:198:src/ai_fashion_house/utils/genai_client.py
def _image_gen_max_retries() -> int:
    return max(1, int(os.getenv("IMAGE_GEN_MAX_RETRIES", "3")))
...
            if not is_rate_limited or attempt >= max_retries:
                raise
```

setup-rag 全表 caption（高成本一次性任务）：

```116:196:src/ai_fashion_house/create_rag.py
def create_gemini_captions_table():
    ...
    ML.GENERATE_TEXT(MODEL ..., (
      SELECT ... FROM `bigquery-public-data.the_met.images` ...
      WHERE objects.department = "Costume Institute"
      AND objects.is_public_domain = TRUE
      AND (LOWER(objects.object_name) LIKE "%dress%" ...)
```

Lace 每次 2 张图 + Veo 400 重试：

```31:31:src/ai_fashion_house/agents/lace_visual_agent/tools.py
GARMENT_IMAGE_COUNT = 2
```

```140:146:src/ai_fashion_house/agents/lace_visual_agent/tools.py
    except ClientError as e:
        if e.code != 400:
            raise
        video = _try_generate_video(prompt, gcs_image_uri=None)
```

Marketing Agent 禁用视频（Start Design 不含 Veo）：

```12:12:src/ai_fashion_house/agents/marketing_agent/prompts.py
        "Do not generate video. The media gallery for this workflow shows design inspirations and the fashion image only.\n"
```
