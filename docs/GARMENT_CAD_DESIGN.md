---
title: 服装美工图（CAD 工程风）功能方案
date: 2026-07-03
status: 设计稿
audience: 产品、设计、工程
related:
  - ./FABRIC_PATTERN_VARIATION_DESIGN.md
  - ./BILLING_CREDITS_OPS.md
  - ./SSE_MIGRATION_EVALUATION.md
---

# 服装美工图（CAD 工程风）功能方案

> **目标：** 用户在全景织造师页面用口语描述服装/面料制图需求（可选 1 张参考图），系统经 LLM 编译英文 Prompt + Negative Prompt，生成 **1 张** 二维 CAD 工程风线稿；支持基于反馈的迭代修改。

---

## 1. 背景与定位

全景织造师现有模式对比：

| 模式 | 输出风格 | 典型用途 |
|------|----------|----------|
| 成衣效果图 | Editorial 模特上身、立体光影 | 面料上身提案 |
| 花纹变体设计 | 1:1 平铺面料 swatch | 同材质新花型 |
| 模特换装 | 虚拟试穿合成图 | 款式预览 |
| **服装美工图（新增）** | **2D 扁平 CAD / 工程网格线稿** | 裁片示意、工艺结构、辅料平面技术图 |

美工图强调：**绝对二维平面、黑白矢量线稿、技术网格背景**，严禁 3D 渲染与立体透视。

---

## 2. 用户价值

| 用户 | 场景 | 价值 |
|------|------|------|
| 设计师 | 快速出裁片/领口/蕾丝条带平面示意 | 减少手绘 CAD 草图时间 |
| 工厂 / 跟单 | 与客户对齐结构细节 | 可视化工艺沟通 |
| 面料开发 | 印花花型 + 尺寸标注示意 | 补充花纹变体之外的工程视角 |

---

## 3. 产品形态

在 **全景织造师** 增加第 4 个模式切换：**服装美工图**。

| 输入 | 输出 |
|------|------|
| 文本需求（必填）+ 参考图（可选，最多 1 张） | 1 张 CAD 工程风美工图 + 编译 Prompt 摘要 |

### 3.1 核心交互

1. 用户填写口语化制图需求，例如：「服装针织罗纹领口的平面技术图，带网格背景」。
2. 可选上传 1 张参考图（服装裁片、面料细节等）。
3. 点击「生成美工图」→ 展示生成图与编译后的 English Prompt / Negative Prompt。
4. 若需微调（如「去掉右上角翻页样式」），填写修改意见后「应用修改并重新生成」。
5. **每次生成或迭代均扣积分**（见 §7）。

### 3.2 输出规格

| 输出 | 规格 |
|------|------|
| 美工图 | PNG，1:1，2D flat CAD line art |
| Prompt 摘要 | Markdown（English Prompt + Negative Prompt） |
| 作品库 | `section_key`: `cad_reference` / `cad_result` |

---

## 4. 功能边界

### 4.1 做什么

- 将用户口语需求转为专业制图 Prompt
- 生成 CAD / 工程风 2D 线稿示意
- 支持基于反馈的 Prompt 迭代（小改、元素剔除）
- 保存至作品库

### 4.2 不做什么

- **不承诺**生成可直接投产的 CAD / PLT / 刺绣机文件
- 不保证毫米级尺寸精度（标注为示意性）
- 不替代专业 CAD 软件（如 Gerber、Optitex）
- 不自动识别知识产权风险

---

## 5. Agent 设计

独立模块 `garment_cad_agent/`，**不修改** `fabric_weaver_agent` 花纹变体 pipeline。

```text
garment_cad_agent/
├── prompts.py   # get_garment_cad_prompt / get_garment_cad_iteration_prompt / parse
├── tools.py     # upload、compile_cad_prompt、generate_cad_image
└── workflow.py  # run_garment_cad_generation
```

### 5.1 工作流

```mermaid
flowchart TD
  A[用户输入需求 + 可选参考图] --> B[上传到 GCS]
  B --> C{是否迭代?}
  C -->|否| D[get_garment_cad_prompt → generate_text]
  C -->|是| E[get_garment_cad_iteration_prompt → generate_text]
  D --> F[parse_cad_prompt_response]
  E --> F
  F --> G[generate_image_from_prompt]
  G --> H[保存作品库 + SSE 回传]
```

---

## 6. API / SSE 契约

### 6.1 请求

`POST /api/workflows/fabric-weaver/garment-cad`

```json
{
  "session_id": "uuid",
  "images": [],
  "user_requirement": "服装针织罗纹领口的平面技术图，带网格背景",
  "feedback": "",
  "current_prompt": ""
}
```

| 字段 | 说明 |
|------|------|
| `user_requirement` | 必填（初次与迭代均需保留原始需求上下文） |
| `images` | 0–1 张参考图 |
| `feedback` | 迭代修改意见；非空时走 iteration prompt |
| `current_prompt` | 上次编译的 English Prompt；迭代时必填 |

校验：

- 初次：`user_requirement` 非空
- 迭代：`feedback` + `current_prompt` 非空

### 6.2 SSE 事件

| 事件 | phase | 说明 |
|------|-------|------|
| `log` | `garment_cad` | 进度 stage: upload / compile / generate / save |
| `text_response` | `garment_cad` | Markdown 摘要；含 `compiled_prompt`、`negative_prompt` 字段供 UI 迭代 |
| `artifact` | `garment_cad` | `section_key=cad_result` |
| `fabric_weaver_garment_cad_complete` | — | 完成 |
| `error` / `done` | — | 失败 / 结束 |

---

## 7. 计费

| Activity key | 默认积分 | 环境变量 |
|--------------|----------|----------|
| `fabric_weaver:garment_cad` | **30** | `BILLING_CREDITS_FABRIC_WEAVER_GARMENT_CAD` |

每次生成或迭代均预扣 30 积分；失败时按现有 job refund 机制退还。

---

## 8. 提示词策略

### 8.1 初次生成 — `get_garment_cad_prompt(user_requirement)`

核心约束：

- 2D Flat Projection，Industrial Design Perspective
- Technical Grid / Blueprint Background
- Pure Black and White Vector Line Art
- 输出 English Prompt + Negative Prompt
- Negative 必含：3D shadow, realistic rendering, gradient textures, volumetric lighting

### 8.2 迭代修改 — `get_garment_cad_iteration_prompt(current_prompt, feedback)`

- 严禁大改：保留品类、网格背景、CAD 线条风格
- 元素剔除：从 Prompt 移除修饰词，Negative 中显式排除
- 翻页对冲：`without page curl`, `no dog-ear corners`, `flat flat edges`

### 8.3 解析 — `parse_cad_prompt_response(text)`

从 LLM 输出解析 English Prompt 与 Negative Prompt；失败时 fallback 全文作 positive + 固定 negative 模板。

---

## 9. 前端（Panorama Weaver）

- 第 4 模式 Tab：`PAGE_MODE_GARMENT_CAD`
- 独立 state：`cadRequirement`, `cadFeedback`, `cadCurrentPrompt`, `cadArtifacts`, `loadingCad`
- 参考图与 pattern 模式相同 UI（单图 slot），但文案标明可选
- 不展示视频生成区块
- i18n：`panoramaWeaver.modeGarmentCad` 等

---

## 10. 测试与验收

- `tests/test_garment_cad_prompts.py` — prompt 与 parse
- `tests/test_api_workflows.py` — endpoint 422/202
- 手动：织造师 → 美工图 → 文本生成 → 迭代 → 积分扣 30 → 作品库可见
