---
title: 模特换装流程与实现原理
date: 2026-07-02
status: 现行实现
audience: 产品、设计、工程
related:
  - ./FABRIC_PATTERN_VARIATION_DESIGN.md
  - ./SSE_MIGRATION_EVALUATION.md
  - ./BILLING_CREDITS_OPS.md
---

# 模特换装流程与实现原理

> **功能定位：** 全景织造师「模特换装」将指定成衣穿到模特照片上，尽量保留模特姿态、背景与配饰。支持两种输入路径，最终统一由 **Replicate IDM-VTON** 完成像素级换装推理。

---

## 1. 设计原理

### 1.1 为什么用 IDM-VTON，而不是纯 Gemini 编辑？

早期方案曾用 Gemini 两阶段（面料生成成衣 → 合成到模特），但容易出现「只换色、不换花纹」或花纹漂移。  
**IDM-VTON**（Improved Diffusion Models for Virtual Try-On）是专用虚拟试穿扩散模型，输入 **模特图 + 成衣图 + 文本描述 + 品类**，在保持人体结构的前提下替换服装区域，更适合生产级换装。

| 能力 | Gemini 图像编辑 | IDM-VTON |
|------|-----------------|----------|
| 花纹保真 | 易做色调迁移 | 以成衣参考图为主 |
| 人体/姿态 | 可能改脸、改背景 | 以 `human_img` 为锚点 |
| 品类控制 | 弱 | `category` + `garment_des` 显式参数 |
| 延迟/成本 | 视 prompt 而定 | Replicate 按次计费 |

当前架构：**Gemini 仅负责「布料 → 纯成衣图」**（布料模式）；**换装本身一律 IDM-VTON**。

### 1.2 两种输入模式的设计意图

```text
                    ┌─────────────────────────────────────┐
                    │           用户输入                     │
                    │  模特图 human_img  +  参考图 garm_img   │
                    └─────────────────┬───────────────────┘
                                      │
              from_fabric=false       │       from_fabric=true
         （成衣图模式，默认）          │      （布料生成图模式）
                                      │
    参考图 = 用户上传的成衣平铺/挂拍    │    参考图 = 用户上传的布料图
    category / garment_des 由用户填写  │         ↓
              │                       │    Gemini 面料解析
              │                       │         ↓
              │                       │    Gemini 生成纯成衣平铺图
              │                       │    （无模特，ghost / lay-flat）
              └───────────┬───────────┘
                          ↓
              Replicate IDM-VTON（human_img + garm_img）
                          ↓
                   try_on_image_1.png
```

| 模式 | `from_fabric` | `garm_img` 来源 | 是否调用 Gemini | 作品库保存 |
|------|---------------|-----------------|-----------------|------------|
| **成衣图** | `false` | 用户上传成衣图 | 否 | 仅换装结果 |
| **布料生成图** | `true` | Gemini 生成的 `try_on_garment_1.png` | 是（解析 + 生图） | 成衣图 + 换装结果 |

**成衣图模式**路径更短、积分更低（35），适合已有成衣参考的用户。  
**布料生成图模式**从面料出发先「做出一件同款廓形的成衣」，再试穿，适合只有布料的场景，积分更高（50）。

### 1.3 不在 UI 展示解析结果

布料模式内部仍会调用 `analyze_fabric_reference` 生成面料规格文本，但**仅作为 Gemini 生图的 prompt 上下文**，不通过 SSE `text_response` 推给前端，避免干扰用户、减少长文本等待。

---

## 2. 系统架构

```mermaid
sequenceDiagram
    participant UI as PanoramaWeaver
    participant API as FastAPI
    participant Guard as workflow_guard
    participant Bill as billing
    participant Job as run_fabric_weaver_try_on
    participant Pipe as run_try_on_generation
    participant GCS as Google Cloud Storage
    participant Gemini as Vertex Gemini
    participant Rep as Replicate IDM-VTON
    participant Lib as 作品库

    UI->>API: POST /workflows/fabric-weaver/try-on (SSE)
    API->>Guard: 用户/会话锁
    alt 409 已有进行中任务
        Guard-->>UI: Conflict
    end
    API->>Bill: 预扣积分（按 from_fabric）
    API-->>UI: event job_started
    API->>Job: 后台协程

    Job->>Pipe: run_try_on_generation
    Pipe->>GCS: upload_try_on_images
    Pipe-->>UI: log stage=upload

    alt from_fabric=true
        Pipe->>Gemini: analyze_fabric_reference
        Pipe-->>UI: log stage=analyze
        Pipe->>Gemini: generate_try_on_flat_garment
        Pipe-->>UI: log stage=garment
        Pipe-->>UI: artifact try_on_garment_1.png
    end

    Pipe->>Rep: run_idm_vton (BytesIO 直传)
    loop 每 15s 心跳
        Pipe-->>UI: log stage=generate
    end
    Pipe-->>UI: artifact try_on_image_1.png
    Job->>Lib: persist_artifacts_to_library
    Job-->>UI: fabric_weaver_try_on_complete + done
    Job->>Guard: 释放锁
```

### 2.1 分层职责

| 层 | 模块 | 职责 |
|----|------|------|
| UI | `ui/src/pages/PanoramaWeaver/index.jsx` | 上传、模式切换、参数表单、SSE 进度、结果 gallery |
| SSE 客户端 | `ui/src/lib/agentStream.js` | POST + 同连接 SSE；**禁止自动重试 POST**（防重复扣费） |
| API | `src/ai_fashion_house/web/api.py` | 校验 Body、积分预检、启动 Job |
| 编排 | `src/ai_fashion_house/web/workflows.py` | SSE 事件、作品库、错误脱敏、失败退款 |
| 流水线 | `workflow.py` → `run_try_on_generation` | 上传 →（可选 Gemini）→ IDM-VTON |
| 推理 | `tools.py` / `replicate_client.py` | 成衣生图、VTON 参数组装 |
| 防护 | `workflow_guard.py` | 同用户 / 同 session 并发锁 → 409 |

---

## 3. 产品交互

- 入口：全景织造师 → **「模特换装」**（`PAGE_MODE_TRY_ON`）
- Checkbox **「布料生成图」** 默认不勾选

### 3.1 成衣图模式（`from_fabric=false`）

| 输入 | 映射到 IDM-VTON |
|------|-----------------|
| 模特图 | `human_img` |
| 成衣图（平铺/挂拍） | `garm_img` |
| 服装描述，如「短袖圆领 T 恤」 | `garment_des` |
| 服装类别：上装 / 下装 / 连衣裙 | `category`：`upper_body` / `lower_body` / `dresses` |

流程：**上传 → 直接 VTON**，无 Gemini。

### 3.2 布料生成图模式（`from_fabric=true`）

| 输入 | 用途 |
|------|------|
| 模特图 | `human_img` |
| 布料图 | Gemini 参考图 + 面料解析 |
| 成衣廓形描述（英文更佳） | 生图 prompt + 推断 `category` / `garment_des` |
| （可选）布料换色 + 目标颜色 | 生图 prompt 中的 `FABRIC RECOLOR` 块 |

流程：**上传 → Gemini 面料解析 → Gemini 纯成衣生图 → VTON**。

结果 UI：**生成的成衣图** 与 **换装结果** 同一行并排展示（`try-on-row` layout）。

---

## 4. 后端实现流程（逐步）

入口函数：`run_try_on_generation`（`src/ai_fashion_house/agents/fabric_weaver_agent/workflow.py`）

### 阶段 0：任务创建与计费

1. `POST /api/workflows/fabric-weaver/try-on`，Header `Accept: text/event-stream`
2. `workflow_guard`：同一用户只能有 1 个进行中的 `fabric_weaver/try_on`；同一 `session_id` 不可并行
3. 按 `from_fabric` 预扣积分（见 §8）；失败 `refund_workflow_job`
4. 创建 Job，后台执行 `run_fabric_weaver_try_on`

### 阶段 1：upload — 上传参考图

**函数：** `upload_try_on_images`（`tools.py`）

| GCS 路径 | 内容 |
|----------|------|
| `fabric_weaver/{session_id}/model_reference.{png\|jpg}` | 模特图 |
| `fabric_weaver/{session_id}/fabric_reference.{png\|jpg}` | 布料图或成衣图 |

解码请求体中的 base64，写入 GCS；后续 Gemini 读 GCS URI，Replicate 读内存 `BytesIO`（避免本地开发 IAM 签名 URL 问题）。

### 阶段 2a：analyze + garment — 仅布料模式

#### 2a.1 面料解析

**函数：** `analyze_fabric_reference`  
**模型：** Vertex `gemini-2.5-flash`（vision）  
**输出：** Markdown 面料规格（花型、尺度、镂空、色相等），**不返回 UI**。

#### 2a.2 纯成衣生图

**函数：** `generate_try_on_flat_garment`  
**Prompt：** `get_try_on_flat_garment_prompt`（`prompts.py`）

**生图原则：**

- 输出必须是 **单件服装产品图**（ghost mannequin / lay-flat）
- **禁止**出现模特、 runway、场景
- 花纹保真：motif、repeat unit、scale、openwork 与布样一致
- 若勾选换色：复用成衣效果图的 `FABRIC RECOLOR` 逻辑，按目标 hex / Pantone 渲染，仍保持花型结构

**调用：** `generate_image_from_prompt`，宽高比 `3:4`，参考图为布料 GCS URI。  
**输出：** `try_on_garment_1.png` → GCS + SSE `artifact`（section 成衣图）。

**VTON 参数推断（布料模式）：**

```python
vton_category, _ = _infer_idm_vton_category("", extra_constraints)
vton_garment_des = extra_constraints.strip() or "fashion garment"
```

`_infer_idm_vton_category` 根据廓形描述关键词匹配：

| category | 关键词示例 | IDM-VTON `force_dc` |
|----------|------------|---------------------|
| `dresses` | dress, gown, wedding, 连衣裙, 婚纱… | `true` |
| `lower_body` | pants, skirt, 裤, 半裙… | `false` |
| `upper_body` | 默认 | `false` |

### 阶段 2b：成衣模式 — 跳过 Gemini

直接使用用户上传的成衣 bytes 作为 `garm_img`，`category` 与 `garment_des` 来自请求体，**不做**关键词推断。

### 阶段 3：generate — Replicate IDM-VTON

**函数：** `generate_try_on_idm_vton` → `run_idm_vton`（`replicate_client.py`）

**默认模型：**

```text
cuuupid/idm-vton:0513734a452173b8173e907e3a59d19a36266e55b48528559432bd21c7d7e985
```

**Replicate 输入映射：**

| 参数 | 来源 |
|------|------|
| `human_img` | 模特图 `BytesIO` |
| `garm_img` | 成衣图 bytes（用户上传或 Gemini 生成） |
| `garment_des` | 用户描述或廓形描述（≤500 字符） |
| `category` | 用户选择或推断 |
| `force_dc` | `category == "dresses"` 时为 `true` |
| `crop` | 模特图宽高比偏离 3:4（±8%）时为 `true` |
| `steps` | `REPLICATE_IDM_VTON_STEPS`，默认 30 |
| `seed` | `REPLICATE_IDM_VTON_SEED`，默认 42 |

**推理原理（简述）：**

IDM-VTON 在预训练扩散模型上，以模特图为人体先验、成衣图为服装先验，在指定 `category` 对应的身体区域生成与参考成衣一致的穿着效果。`garment_des` 辅助模型理解品类与结构；`force_dc` 针对连衣裙类启用 dress code 约束；`crop` 在非标准构图时先裁剪人体区域以提升对齐。

**等待期间：** 每 15 秒推送 `log`（`stage=generate`）作为 SSE 心跳，降低长连接超时概率。

**输出：** 下载 `replicate.delivery/.../output.jpg` → 存 GCS `try_on_image_1.png` → SSE `artifact`。

### 阶段 4：save — 持久化

| 产物 | 成衣模式入库 | 布料模式入库 |
|------|-------------|-------------|
| `try_on_garment_1.png` | 否 | 是 |
| `try_on_image_1.png` | 是 | 是 |

`persist_artifacts_to_library`，`workflow=fabric_weaver`。  
内存会话 `FabricWeaverSession.try_on_images` 更新，供后续「动态展示视频」选用。

---

## 5. 前端实现要点

### 5.1 请求体（`handleGenerateTryOn`）

```javascript
{
  session_id,           // 客户端 UUID
  model_image,          // 压缩后 base64
  fabric_image,         // 布料或成衣
  from_fabric: tryOnFromFabric,
  extra_constraints,    // 布料模式：廓形描述
  garment_description,  // 成衣模式：服装描述
  category,             // 成衣模式：upper_body | lower_body | dresses
  recolor_fabric,       // 仅布料模式有效
  fabric_color,
  fabric_pantone,
}
```

### 5.2 防重复提交

- `tryOnInFlightRef` + `loadingTryOn` 防止连点
- `agentStream.js`：`openWhenHidden: true`；收到 `done` 后 `AbortController` 关闭流；**禁止 fetch-event-source 对 POST 自动重试**（避免同一 session 重复调用 Replicate）

### 5.3 SSE 事件处理

| 事件 | UI 行为 |
|------|---------|
| `log` | 进度面板 |
| `artifact` | `section_name=成衣图` → 左栏；其余 → 换装结果 |
| `fabric_weaver_try_on_complete` | 结束 loading |
| `error` / `done` | 错误提示 / 关闭 loading |

不处理 `text_response`（无场景/面料解析展示）。

---

## 6. API 参考

**`POST /api/workflows/fabric-weaver/try-on`**

```json
{
  "session_id": "uuid",
  "model_image": { "data": "<base64>", "mime_type": "image/png" },
  "fabric_image": { "data": "<base64>", "mime_type": "image/png" },
  "from_fabric": false,
  "extra_constraints": "",
  "garment_description": "short sleeve round neck T-shirt",
  "category": "upper_body",
  "recolor_fabric": false,
  "fabric_color": "#C4A77D",
  "fabric_pantone": ""
}
```

| 字段 | 成衣模式 | 布料模式 |
|------|----------|----------|
| `from_fabric` | `false` | `true` |
| `garment_description` | 必填 | 忽略 |
| `category` | 必填 | 忽略（后端推断） |
| `extra_constraints` | 忽略 | 必填 |
| `recolor_fabric` / `fabric_color` / `fabric_pantone` | 忽略 | 可选 |

**响应：** 同连接 SSE（`job_started` → `log` / `artifact` → `done`）  
**并发：** 进行中重复 POST → **409**  
**积分不足：** **402**

---

## 7. 安全与可靠性

| 机制 | 说明 |
|------|------|
| 并发锁 | `workflow_guard.py`，任务结束 `finally` 释放 |
| 积分预扣 | 按 `from_fabric` 区分计费键；失败退款 |
| 错误脱敏 | Replicate 402 / 内部错误不暴露原始英文账单链接 |
| 图片传输 | Replicate 用 `BytesIO` 直传，不依赖 GCS 签名 URL |

---

## 8. 积分消耗

| 模式 | 每次积分 | 计费键 | 环境变量 |
|------|----------|--------|----------|
| 成衣图换装 | **35** | `fabric_weaver:try_on` | `BILLING_CREDITS_FABRIC_WEAVER_TRY_ON` |
| 布料生成图换装 | **50** | `fabric_weaver:try_on_from_fabric` | `BILLING_CREDITS_FABRIC_WEAVER_TRY_ON_FROM_FABRIC` |

任务创建时根据请求体 `from_fabric` 预扣；workflow 失败调用 `refund_workflow_job`。

另需 Replicate 账户余额（与平台积分独立）。

---

## 9. 环境变量

| 变量 | 必填 | 说明 |
|------|------|------|
| `REPLICATE_API_TOKEN` | 是 | Replicate API |
| `REPLICATE_IDM_VTON_MODEL` | 否 | 模型 version 覆盖 |
| `REPLICATE_IDM_VTON_STEPS` | 否 | 默认 30 |
| `REPLICATE_IDM_VTON_SEED` | 否 | 默认 42 |
| `MEDIA_FILES_BUCKET_GCS_URI` | 是 | 参考图与结果存储 |
| Vertex / GCP | 是 | 布料模式 Gemini 解析与生图 |
| `BILLING_CREDITS_FABRIC_WEAVER_TRY_ON` | 否 | 默认 35 |
| `BILLING_CREDITS_FABRIC_WEAVER_TRY_ON_FROM_FABRIC` | 否 | 默认 50 |

详见 `.env.example`。

---

## 10. 代码索引

| 模块 | 路径 |
|------|------|
| UI | `ui/src/pages/PanoramaWeaver/index.jsx` |
| SSE 客户端 | `ui/src/lib/agentStream.js` |
| 结果展示 | `ui/src/components/AgentArtifactGallery/index.jsx`（`layout=try-on-row`） |
| API Body | `src/ai_fashion_house/web/api.py` → `FabricWeaverTryOnBody` |
| 工作流编排 | `src/ai_fashion_house/web/workflows.py` → `run_fabric_weaver_try_on` |
| 业务流水线 | `src/ai_fashion_house/agents/fabric_weaver_agent/workflow.py` → `run_try_on_generation` |
| 上传 / VTON 封装 | `src/ai_fashion_house/agents/fabric_weaver_agent/tools.py` |
| 成衣生图 Prompt | `prompts.py` → `get_try_on_flat_garment_prompt` |
| Replicate 客户端 | `src/ai_fashion_house/utils/replicate_client.py` → `run_idm_vton` |
| 并发锁 | `src/ai_fashion_house/web/workflow_guard.py` |
| 积分 | `src/ai_fashion_house/services/billing.py` |
| 测试 | `tests/test_replicate_idm_vton.py`、`tests/test_workflow_guard.py`、`tests/test_fabric_weaver_try_on_prompts.py` |

---

## 11. 能力边界

| 项目 | 说明 |
|------|------|
| 输入 | 固定 1 模特 + 1 参考图 |
| 花纹保真 | 布料模式依赖 Gemini 生图 + VTON 两级；复杂蕾丝/遮挡姿势可能仍有偏差 |
| 配饰 | VTON 主要替换主服装；围巾、手袋等边缘可能轻微受影响 |
| 面部 | AI 虚拟试穿，面部与遮挡区域可能存在偏差（UI 免责声明） |
| 历史方案 | `prompts.py` 中 Gemini 两阶段 composite prompt **已不在生产路径使用** |

---

## 12. 本地验证

```bash
# 启动 API（需 REPLICATE_API_TOKEN、GCS、Vertex）
ai-fashion-house start --reload

# 单元测试
pytest tests/test_replicate_idm_vton.py tests/test_workflow_guard.py \
       tests/test_fabric_weaver_try_on_prompts.py tests/test_billing.py::test_try_on_credit_estimates_by_mode -q
```

前端：全景织造师 → 模特换装 → 分别测试成衣图模式与布料生成图模式，观察进度面板与并排结果。
