---
title: 模特换装流程说明
date: 2026-07-02
status: 现行实现
audience: 产品、设计、工程
related:
  - ./FABRIC_PATTERN_VARIATION_DESIGN.md
  - ./SSE_MIGRATION_EVALUATION.md
  - ./BILLING_CREDITS_OPS.md
---

# 模特换装流程说明

> **功能定位：** 全景织造师「模特换装」模式支持两种输入方式：① **布料生成图**（默认不勾选）—— 直接上传成衣图；② **勾选布料生成图** —— 上传布料图，由 Gemini 生成纯成衣平铺图后再换装。最终均通过 Replicate IDM-VTON 将成衣穿到模特身上。

---

## 1. 产品入口

- 页面：`ui/src/pages/PanoramaWeaver/index.jsx` → 模式 **「模特换装」**
- **不展示** 场景解析 / 面料解析等 `text_response` 结果

### 1.1 输入项

| 项 | 说明 |
|----|------|
| 模特图 | 必填，1 张 |
| 右侧参考图 | 必填，1 张（布料或成衣，取决于勾选） |
| **布料生成图**（checkbox，默认 **不勾选**） | 勾选 = 右侧为布料图；不勾选 = 右侧为成衣图 |

### 1.2 两种模式

#### 模式 A：成衣图（默认，`from_fabric=false`）

1. 上传 **模特图 + 成衣图**（平铺/挂拍均可）
2. 填写 **服装描述**（→ Replicate `garment_des`），如「短袖圆领 T 恤」
3. 选择 **服装类别**（→ Replicate `category`）：`upper_body` / `lower_body` / `dresses`
4. 点击「开始换装」→ **直接调用 IDM-VTON**（无 Gemini 场景解析）
5. 结果仅展示 **换装图**；作品库 **只保存换装图**（不上传成衣参考图）

#### 模式 B：布料生成图（`from_fabric=true`）

1. 上传 **模特图 + 布料图**
2. 填写 **成衣廓形描述**（英文更佳），用于 Gemini 生图
3. 点击「开始换装」：
   - Gemini 解析面料 → 生成 **纯成衣图**（无模特、平铺/ghost 风格）
   - 成衣图作为 `garm_img` 调用 IDM-VTON
   - `category` / `garment_des` 由廓形描述自动推断
4. 结果展示 **生成的成衣图 + 换装图**；作品库 **两者均保存**

---

## 2. 端到端流程

```mermaid
flowchart TD
    A[用户 POST try-on] --> B{from_fabric?}
    B -->|否| C[上传模特 + 成衣图]
    C --> D[Replicate IDM-VTON]
    B -->|是| E[上传模特 + 布料图]
    E --> F[Gemini 面料解析]
    F --> G[Gemini 生成纯成衣图]
    G --> D
    D --> H[SSE artifact + 作品库]
```

---

## 3. API

**`POST /api/workflows/fabric-weaver/try-on`**

```json
{
  "session_id": "uuid",
  "model_image": { "data": "<base64>", "mime_type": "image/png" },
  "fabric_image": { "data": "<base64>", "mime_type": "image/png" },
  "from_fabric": false,
  "extra_constraints": "",
  "garment_description": "short sleeve round neck T-shirt",
  "category": "upper_body"
}
```

| 字段 | 成衣模式 | 布料模式 |
|------|----------|----------|
| `from_fabric` | `false` | `true` |
| `garment_description` | 必填 | 忽略 |
| `category` | 必填 | 忽略（后端推断） |
| `extra_constraints` | 忽略 | 必填（廓形描述） |

**SSE 事件：** `log` / `artifact` / `fabric_weaver_try_on_complete` / `done` / `error`（无 `text_response`）

**并发保护：** 同一用户或同一 `session_id` 进行中任务 → HTTP **409**

---

## 4. 后端阶段

| 阶段 | 成衣模式 | 布料模式 |
|------|----------|----------|
| upload | `upload_try_on_images` | 同左 |
| analyze | — | `analyze_fabric_reference`（内部，不返回 UI） |
| garment | — | `generate_try_on_flat_garment`（Gemini 生图） |
| generate | `generate_try_on_idm_vton` | 同左，`garm_img`=生成的成衣 bytes |
| save | 作品库：仅 `try_on_image_1.png` | 作品库：成衣 + 换装 |

**输出文件：**

- `try_on_garment_1.png` — 布料模式 Gemini 成衣（仅布料模式）
- `try_on_image_1.png` — 换装结果

---

## 5. 代码索引

| 模块 | 路径 |
|------|------|
| UI | `ui/src/pages/PanoramaWeaver/index.jsx` |
| API Body | `src/ai_fashion_house/web/api.py` → `FabricWeaverTryOnBody` |
| 编排 | `src/ai_fashion_house/web/workflows.py` → `run_fabric_weaver_try_on` |
| 流水线 | `src/ai_fashion_house/agents/fabric_weaver_agent/workflow.py` → `run_try_on_generation` |
| 成衣生图 | `tools.py` → `generate_try_on_flat_garment` |
| 换装 | `tools.py` → `generate_try_on_idm_vton` / `replicate_client.py` |
| 成衣 Prompt | `prompts.py` → `get_try_on_flat_garment_prompt` |

---

## 6. 环境变量

| 变量 | 说明 |
|------|------|
| `REPLICATE_API_TOKEN` | IDM-VTON 必填 |
| `MEDIA_FILES_BUCKET_GCS_URI` | 图片存储 |
| Vertex / Gemini | 布料模式生图与面料解析 |

详见 `.env.example`。
