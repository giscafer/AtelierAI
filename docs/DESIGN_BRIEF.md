---
title: 设计简报（Design Brief）设计与实现
date: 2026-06-29
status: 已实现（设计工坊工作流）
audience: 产品、工程、面试准备
related:
  - ./ATELIER_AI_PRODUCT_INTRO.md
  - ./USER_SYSTEM_DESIGN.md
  - ./SSE_MIGRATION_EVALUATION.md
---

# 设计简报（Design Brief）设计与实现

> **范围说明：** 本文档描述 Atelier AI 中「设计简报 / Design Brief」的业务含义、产品边界与代码实现路径。适用于 onboarding、架构评审与面试口述准备。

---

## 1. 业务概念

在服装行业中，**Design Brief（设计简报）** 是立项与打样前的方向说明：用自然语言描述团队想探索的款式方向，例如：

- **廓形**：A 字中长裙、盖袖、收腰
- **面料意向**：蕾丝、丝绸、花卉印花
- **时代 / 风格**：维多利亚、1920s、极简当代
- **场景**：皇家舞会、日常通勤、展会推介

Atelier AI 中的 Brief **不是** Excel 式结构化表单（没有固定字段 schema），而是 **一段自由文本**，作为 **设计工坊（Design Studio）** 工作流的唯一核心文本输入。

---

## 2. 产品边界

### 2.1 哪些工作流使用 Brief？

| 工作流 | 文本输入 | 产品命名 | 持久化字段 | 说明 |
|--------|----------|----------|------------|------|
| **设计工坊** | 必填自然语言 | 设计简报 / Design brief | `design_brief` | Brief 即 workflow 起点 |
| **全景织造师** | 可选 `extra_constraints` | 成图创意约束 | 无 | 以面料参考图为主，文本为补充约束 |
| **服装三视图** | 无 | — | 无 | 仅上传参考图 |
| **作品库** | 用户可编辑 `notes` | 备注 | `notes` | 与创建时的 `design_brief` 分离 |

### 2.2 与「账单摘要」的区别

代码中存在 `get_user_billing_brief()`（`services/billing.py`），用于管理后台展示用户的套餐与积分快照，**与设计 Brief 无关**，命名上的 `brief` 仅表示「摘要」。

### 2.3 设计取舍

| 决策 | 理由 |
|------|------|
| 自由文本而非结构化表单 | 打样前期用户往往只有模糊方向，自然语言门槛最低 |
| 1000 字上限 | 控制 LLM token 成本与 GCS metadata 体积 |
| API 字段名 `prompt`，库字段名 `design_brief` | Agent 侧习惯称 user prompt；产品 / 作品库侧贴近服装业务语义 |
| 无 Brief 版本管理 | 一次会话一条 Brief，绑定 `session_id`；修改需重新跑 workflow |

---

## 3. 端到端数据流

```mermaid
flowchart TD
  A[用户输入设计简报] --> B["DesignStudio Textarea（max 1000）"]
  B --> C["POST /api/workflows/start-design { prompt }"]
  C --> D[Job 创建 + SSE 流式事件]
  D --> E[run_start_design]
  E --> F["ADK user message = prompt"]
  F --> G["ParallelAgent: MET RAG + Web Search"]
  G --> H["prompt_writer_agent → enhanced_prompt"]
  H --> I[产出 moodboard / 成图等 artifact]
  I --> J["persist_artifacts_to_library(design_brief=prompt)"]
  J --> K[作品库展示 / 搜索 / 按 session 分组]
```

### 3.1 前端（`ui/src/pages/DesignStudio/index.jsx`）

- 多行 `Textarea`，`DESIGN_BRIEF_MAX_LENGTH = 1000`
- i18n 标签：`home.promptLabel` → 「设计简报 / Design brief」
- 提交：`runWorkflowJob('start-design', { prompt: inputValue }, ...)`
- 输入通过 React Query 按语言缓存在本地（`queryKey: ['agentPrompt', lang]`），无独立后端 Brief CRUD

### 3.2 API（`src/ai_fashion_house/web/api.py`）

```python
class StartDesignBody(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=1000)
    session_id: str | None = None
```

- 路由：`POST /api/workflows/start-design`
- 需登录（`get_current_user`）
- 异步 Job + SSE：`GET /api/jobs/{id}/events`（非 WebSocket）

### 3.3 Workflow（`src/ai_fashion_house/web/workflows.py`）

`run_start_design` 核心步骤：

1. 校验 `prompt` 非空，否则 emit error 并标记 job failed
2. 将 `prompt` 包装为 ADK `types.Content(role="user", parts=[types.Part(text=prompt)])`
3. 驱动 `fashion_design_agent`（`runner.run_async`）
4. 最终响应后调用 `emit_session_artifacts(..., design_brief=prompt)` 归档

### 3.4 Agent 编排（`src/ai_fashion_house/agents/fashion_design_agent/`）

Brief 作为 **首条 user message** 进入 ADK，**不经独立 NLP 解析模块**，由子 Agent 在对话上下文中理解：

```
SequentialAgent (fashion_design_agent)
├── ParallelAgent (research_agent)
│   ├── met_rag_agent      → output_key: met_rag_results
│   └── search_agent       → output_key: search_results
└── prompt_writer_agent    → output_key: enhanced_prompt
```

| 阶段 | Agent | Brief 的作用 |
|------|-------|--------------|
| 并行检索 | `met_rag_agent` | 根据 Brief 语义在大都会馆藏向量库检索；工具层 `enhance_query()` 做 query 改写 |
| 并行检索 | `search_agent` | 根据 Brief 做当代秀场 / 编辑类网页搜索 |
| 顺序写作 | `prompt_writer_agent` | 融合检索结果生成 **enhanced prompt**（生图指令）；instruction 要求不得引入检索结果以外的外部知识 |

**Brief vs enhanced prompt：**

- **Brief** = 用户原始创意意图（归档至作品库）
- **enhanced prompt** = Agent 基于双源参考合成的下游生图指令（在 session state / agent log 中可见，**不单独持久化为 library 字段**）

### 3.5 持久化（`src/ai_fashion_house/utils/library.py`）

- 存储位置：**GCS blob metadata**（非独立数据库表）
- 常量：`DESIGN_BRIEF_MAX_LENGTH = 1000`
- 写入：`save_image_to_library(..., design_brief=...)` → `metadata["design_brief"] = design_brief[:1000]`
- 读取：`_blob_to_item` 映射为 item 的 `design_brief` 字段

作品库消费场景（`ui/src/pages/LibraryPage/index.jsx`）：

- 按 `session_id` 分组，卡片副标题优先展示 `design_brief`
- 详情预览单独展示「设计简报」区块
- 搜索时 `design_brief` 与 `caption`、`notes` 等一并参与全文匹配

---

## 4. 关键代码索引

| 层级 | 路径 | 职责 |
|------|------|------|
| 前端输入 | `ui/src/pages/DesignStudio/index.jsx` | Brief 输入框与 workflow 触发 |
| 前端展示 | `ui/src/pages/LibraryPage/index.jsx` | `getGroupDesignBrief()`、预览与搜索 |
| i18n | `ui/src/i18n/locales/zh.json` → `home.promptLabel` | 「设计简报」 |
| API 模型 | `src/ai_fashion_house/web/api.py` → `StartDesignBody` | 校验与路由 |
| Workflow | `src/ai_fashion_house/web/workflows.py` → `run_start_design` | Agent 驱动与归档 |
| Agent 根 | `src/ai_fashion_house/agents/fashion_design_agent/agent.py` | Sequential + Parallel 编排 |
| Prompt 写作 | `src/ai_fashion_house/agents/fashion_design_agent/prompts.py` | enhanced prompt 规则 |
| MET 检索 | `src/ai_fashion_house/agents/met_rag_agent/` | 馆藏 RAG + query 增强 |
| 作品库 | `src/ai_fashion_house/utils/library.py` | metadata 读写与搜索 |
| 产品文档 | `docs/ATELIER_AI_PRODUCT_INTRO.md` | Brief 作为可信输入之一 |

---

## 5. 全景织造师的「类 Brief」输入

全景织造师使用 **`extra_constraints`**（成图创意约束），例如：

> A 字中长裙、盖袖 — 请勿改变面料花型或比例尺度

实现差异：

| 维度 | 设计工坊 Brief | 全景织造师 extra_constraints |
|------|----------------|-------------------------------|
| 是否必填 | 是 | 否（可选） |
| 主输入 | 文本 | 面料参考图 |
| API 字段 | `prompt` | `extra_constraints` |
| Agent 注入 | 首条 user message | 写入 fabric weaver prompt 的「Director's additional constraints」段 |
| 作品库 | 存 `design_brief` | **不**写入 `design_brief` |

相关代码：

- 前端：`ui/src/pages/PanoramaWeaver/index.jsx` → `garmentConstraints`
- API：`FabricWeaverImagesBody.extra_constraints`
- Agent：`src/ai_fashion_house/agents/fabric_weaver_agent/prompts.py`

---

## 6. 面试口述参考

### 6.1 30 秒版本

> 我们项目里的 Brief 是设计工坊工作流的核心输入。用户用自然语言描述款式方向，前端限制 1000 字，通过 `POST /workflows/start-design` 以 `prompt` 提交。后端用 Google ADK 跑多 Agent 流水线：Brief 作为首条 user message，并行触发 MET 馆藏 RAG 和网页搜索，再由 PromptWriter 合成 enhanced prompt 生成 moodboard 和成图。同一条 Brief 随 artifact 写入 GCS 作品库 metadata 的 `design_brief` 字段，用于会话分组、展示和搜索。我们没有做结构化 Brief schema，理解交给 Agent；全景织造师则是图为主、可选文本约束，且不持久化为 design_brief。

### 6.2 常见追问

**Q：Brief 有没有做 NLP 结构化解析？**

A：没有独立解析模块。Brief 原样进入 ADK，MET RAG 的 `enhance_query` 在工具层做 query 增强，PromptWriter 做语义融合。

**Q：为什么不用数据库存 Brief？**

A：Brief 与生成物强绑定，存在 GCS blob metadata 里，和 workflow、session_id 一起归档，实现简单，符合「以媒体资产为中心」的作品库模型。

**Q：Brief 为空会怎样？**

A：前端 `maxLength` + API `min_length=1` + workflow 层二次校验，任一层失败则 job 标记 failed。

**Q：和普通 RAG 有什么区别？**

A：Brief 触发的是多 Agent 编排（并行双源检索 + 顺序 prompt 写作 + artifact 产出），不是单次 embedding search；产品强调参考可追溯（MET 开放馆藏 + agent log 可见）。

**Q：可能的改进方向？**

- 可选结构化字段（廓形 / 面料标签）与自然语言并存
- Brief 版本历史与 diff
- 将 enhanced prompt 一并归档便于复盘
- 全景织造师 `extra_constraints` 统一写入 `design_brief` 以支持跨工作流搜索

---

## 7. 相关文档

- [产品介绍](./ATELIER_AI_PRODUCT_INTRO.md) — Brief 在「可信输入」架构中的位置
- [用户体系设计](./USER_SYSTEM_DESIGN.md) — 登录、作品库隔离与计费
- [SSE 迁移评估](./SSE_MIGRATION_EVALUATION.md) — Job + SSE 通信模式
