---
title: 面料花纹变体设计功能方案
date: 2026-07-01
status: 设计稿
audience: 产品、设计、工程
related:
  - ./DESIGN_BRIEF.md
  - ./SSE_MIGRATION_EVALUATION.md
  - ./USER_SYSTEM_DESIGN.md
---

# 面料花纹变体设计功能方案

> **目标：** 用户上传一张布料参考图，Agent 解析其材质、工艺、结构与风格语言，生成若干张“同材质语境、不同花纹样式”的布料设计稿，供面料开发、客户提案与款式系列化使用。

---

## 1. 背景与定位

当前 **全景织造师（Panorama Weaver / `fabric_weaver`）** 的核心能力是：

- 上传面料图
- 分析花型比例、镂空密度、线迹、质感
- 将原面料尽量忠实地应用到成衣效果图

新需求不是“把参考布料原样做成衣服”，而是：

> 保留参考布料的材质工艺、密度层次、视觉语言，生成新的花纹方案。

以用户给出的蕾丝图为例：

- 输入：白色立体刺绣蕾丝、黑底透空、花卉藤蔓、网格与水溶绣混合结构
- 输出：仍然像同一类高端蕾丝面料，但花型可以变为玫瑰藤、几何花窗、羽叶、巴洛克卷草、现代抽象花卉等不同设计稿

这应被定义为 **面料设计稿生成**，而不是成衣渲染、换色、贴图延展或简单图像风格迁移。

---

## 2. 用户价值

| 用户 | 场景 | 价值 |
|------|------|------|
| 面料商 / 工厂 | 根据客户样布快速扩展系列 | 从一张参考图生成多个可提案方向 |
| 服装品牌设计师 | 保留面料工艺但换花型 | 降低找样、改样、沟通成本 |
| 买手 / 销售 | 给客户看“同类不同款” | 提升提案丰富度 |
| 内部设计团队 | 做趋势方向探索 | 快速得到可讨论的视觉草案 |

---

## 3. 产品形态

建议在现有 **全景织造师** 页面增加一个模式切换：

| 模式 | 输入 | 输出 | 适用场景 |
|------|------|------|----------|
| 成衣效果图 | 面料图 + 可选成衣约束 | 模特成衣图 / 四宫格 | 看面料上身效果 |
| 花纹变体设计 | 面料图 + 可选设计方向 | 新面料平铺设计稿 | 扩展面料花型系列 |

默认仍保持当前“成衣效果图”模式，避免影响已有用户习惯。

### 3.1 核心交互

1. 用户上传 1 张布料图，最多可支持 2 张：一张细节图、一张平铺/整体图。
2. 选择输出数量：建议 MVP 固定 4 张。
3. 可选填写设计方向，例如：
   - “保持高级蕾丝质感，生成更现代几何花型”
   - “减少花朵，增加藤蔓与叶片”
   - “做成黑色网纱底上的银色刺绣”
4. 可选选择变体策略：
   - 花卉重构
   - 几何化
   - 疏密变化
   - 边缘/水溶绣强化
   - 色彩方案变化
5. Agent 输出：
   - 面料解析报告
   - 4 张新花纹布料设计稿
   - 每张设计稿的设计说明
   - 可选：继续将某张设计稿应用到成衣效果图

### 3.2 输出规格

MVP 建议输出：

| 输出 | 规格 |
|------|------|
| 花纹设计稿 | PNG/JPEG，1:1 或 3:4，平铺视角 |
| 解析报告 | Markdown 文本 |
| 设计说明 | 每张图 1 段，说明花型变化点 |
| 作品库 | 保存为 `fabric_pattern_variation` 或 `fabric_weaver:pattern_variation` |

中长期可增加：

- 无缝循环纹样（seamless tile）
- 印花/刺绣分层图
- 黑白工艺线稿
- repeat unit 标注图
- 用于工厂打样的工艺参数摘要

---

## 4. 功能边界

### 4.1 做什么

- 解析参考布料的材质与结构语言
- 生成“同系列但不同花型”的布料设计稿
- 支持用户指定设计方向、颜色、疏密、花型主题
- 保留关键工艺特征，例如蕾丝镂空、网底、刺绣线迹、提花层次
- 输出可被作品库管理、收藏、再次生成成衣效果图

### 4.2 不做什么

- 不承诺生成可直接投产的 CAD / 刺绣机文件
- 不在 MVP 中保证严格无缝拼接
- 不自动识别知识产权风险或相似版权花型
- 不把参考花型原样复制成轻微变体
- 不默认生成成衣图，成衣应用作为后续动作

---

## 5. Agent 设计

建议复用现有 `fabric_weaver_agent`，新增一个独立 phase：

```text
fabric_weaver
├── images              # 现有：面料图 -> 成衣效果图
├── video               # 现有：成衣图 -> 视频
└── pattern_variations  # 新增：面料图 -> 新花纹设计稿
```

### 5.1 工作流

```mermaid
flowchart TD
  A[用户上传布料参考图] --> B[上传到 GCS]
  B --> C[Vision 解析面料结构]
  C --> D[生成 Fabric DNA]
  D --> E[规划 4 个花纹变体方向]
  E --> F[逐张生成布料设计稿]
  F --> G[输出设计说明]
  G --> H[保存到作品库]
  H --> I[用户选择某张继续生成成衣效果图]
```

### 5.2 Agent 分工

| 模块 | 职责 | 可复用现有能力 |
|------|------|----------------|
| Reference Uploader | 上传图片到 GCS | `upload_reference_images` |
| Fabric Analyzer | 解析材质、工艺、比例、密度 | `analyze_fabric_reference`，需扩展 prompt |
| Pattern Strategy Planner | 规划不同花纹方向 | 新增 |
| Pattern Image Generator | 生成平铺布料设计稿 | 复用 `generate_image_from_prompt` |
| Artifact Persister | 保存作品库 | `persist_artifacts_to_library` |

### 5.3 Fabric DNA

解析阶段需要从“忠实复刻”转为“抽取可迁移设计语言”。建议输出结构：

```markdown
## Fabric DNA
- Material: embroidered lace / mesh / jacquard / printed textile
- Base structure: mesh ground, openwork, solid embroidery, layered motifs
- Motif language: floral vine, large blossom, leaf clusters, geometric lattice
- Density: solid-to-void ratio, motif spacing, line weight hierarchy
- Craft cues: raised thread, scalloped edge, matte cotton embroidery
- Color system: ground color, thread color, transparency, contrast
- Constraints to preserve: texture, openwork density range, thread hierarchy
- Elements allowed to vary: motif subject, repeat direction, layout rhythm, colorway
```

---

## 6. Prompt 策略

现有 `get_fabric_analysis_prompt()` 强调：

- pattern identity must match reference
- do NOT substitute a different motif
- preserve exact repeat unit

新功能需要相反但更精细的约束：

- **不复制原花型**
- **保留材质与工艺 DNA**
- **生成新的 motif / repeat / layout**
- **维持可制造的布料平铺视角**

### 6.1 分析 Prompt

新增 `get_fabric_dna_prompt()`：

```text
你是一位高级面料设计总监与纺织工艺分析师。
请分析用户上传的布料图，提取可以迁移到新花纹设计中的 Fabric DNA。

重点区分：
1. 必须保留的工艺特征：材质、线迹粗细、镂空密度、网底结构、透明层次、光泽。
2. 可以变化的视觉元素：花朵形状、叶片类型、几何网格、repeat 节奏、边缘形态、色彩方案。
3. 不应复制的内容：原始花型的具体轮廓、独特组合、完全相同的 repeat。

输出 Markdown，并包含英文 Fabric DNA Spec 供图像模型使用。
```

### 6.2 变体规划 Prompt

新增 `get_pattern_variation_plan_prompt(fabric_dna, user_direction, count)`：

```text
基于 Fabric DNA 规划 4 个面料花纹变体方向。
每个方向必须：
- 保留相同材质和工艺语言
- 使用不同的 motif identity
- 有明确的 repeat rhythm
- 适合平铺布料设计稿
- 避免与参考图过度相似
```

示例输出：

| 变体 | 方向 | 说明 |
|------|------|------|
| 1 | Botanical Lace Rework | 保留蕾丝镂空和立体刺绣，花朵改为细长藤蔓 |
| 2 | Geometric Floral Lattice | 将花卉压缩为几何花窗结构 |
| 3 | Sparse Mesh Embroidery | 提高网底留白，降低大花密度 |
| 4 | Baroque Scallop Lace | 强化卷草和扇形边缘 |

### 6.3 生图 Prompt

新增 `get_pattern_variation_image_prompt(...)`，核心规则：

```text
TASK: Generate a new textile pattern design draft based on the reference fabric's material DNA.

Rules:
1. Create a NEW motif and repeat layout. Do not copy the exact original motif.
2. Preserve material construction: lace / mesh / embroidery / jacquard / print characteristics.
3. Preserve thread weight hierarchy, openwork density range, transparency, and tactile finish.
4. Output a flat textile swatch view, evenly lit, no model, no garment, no room scene.
5. The design must look manufacturable as fabric, not a decorative poster.
6. If user requested color changes, apply them only to textile colors.
```

---

## 7. API 设计

### 7.1 新增接口

建议新增 REST + SSE 路径：

```http
POST /api/workflows/fabric-weaver/pattern-variations
Accept: text/event-stream
```

请求体：

```json
{
  "session_id": "optional uuid",
  "images": [
    {
      "data": "base64 image",
      "mime_type": "image/jpeg"
    }
  ],
  "variation_count": 4,
  "design_direction": "保持蕾丝质感，生成更现代几何花型",
  "variation_strategy": "geometric",
  "recolor_fabric": false,
  "fabric_color": "#C4A77D",
  "fabric_pantone": "",
  "seamless_tile": false,
  "aspect_ratio": "1:1"
}
```

字段建议：

| 字段 | 类型 | 默认 | 说明 |
|------|------|------|------|
| `images` | list | 必填 | 1-2 张布料参考图 |
| `variation_count` | int | 4 | MVP 固定 4，后续可开放 1-8 |
| `design_direction` | string | 空 | 用户自然语言方向 |
| `variation_strategy` | enum | `balanced` | 变体策略 |
| `recolor_fabric` | bool | false | 是否改变颜色 |
| `fabric_color` | string | `#C4A77D` | 目标色 |
| `fabric_pantone` | string | 空 | 可选 Pantone |
| `seamless_tile` | bool | false | 是否尝试无缝纹样 |
| `aspect_ratio` | enum | `1:1` | 输出比例 |

### 7.2 SSE 事件

沿用现有事件风格：

```text
log                     # 上传、解析、规划、生成、保存进度
text_response           # Fabric DNA + variation plan
artifact                # 每张花纹设计稿
fabric_pattern_variations_complete
done
error
```

示例：

```json
{
  "workflow": "fabric_weaver",
  "phase": "pattern_variations",
  "stage": "plan",
  "message": "正在规划 4 个新花纹方向..."
}
```

---

## 8. 数据与作品库

### 8.1 作品库字段

建议将工作流仍归为 `fabric_weaver`，通过 `phase` 或 metadata 区分产物类型：

```json
{
  "workflow": "fabric_weaver",
  "phase": "pattern_variations",
  "session_id": "...",
  "filename": "fabric_pattern_variation_1.png",
  "section_name": "面料花纹设计稿",
  "caption": "Geometric Floral Lace",
  "notes": "保留网底和立体刺绣，花型改为几何花窗。"
}
```

如果作品库当前仅以 `workflow` 粗分，可选方案：

| 方案 | 优点 | 缺点 |
|------|------|------|
| `workflow=fabric_weaver` + `phase=pattern_variations` | 与现有全景织造师聚合一致 | 需要作品库 UI 支持 phase |
| `workflow=fabric_pattern_variation` | 分类清晰 | 账单、筛选、i18n 要新增工作流 |

建议 MVP 采用第一种。

### 8.2 后续衔接

作品库中的每张花纹设计稿应支持：

- 收藏、备注、公开展示
- 作为新参考图进入“成衣效果图”模式
- 作为参考图继续生成下一轮花纹变体

---

## 9. 前端设计

### 9.1 Panorama Weaver 页面改造

建议页面顶部增加模式分段控件：

```text
[ 成衣效果图 ] [ 花纹变体设计 ]
```

花纹变体模式下展示：

- 上传区：沿用现有布料参考图上传
- 设计方向输入框：`想探索什么新花型？`
- 变体策略菜单：
  - 综合变化
  - 花卉重构
  - 几何化
  - 疏密调整
  - 边缘结构变化
  - 色彩变化
- 输出数量：MVP 固定 4，展示为只读说明即可
- 生成按钮：`生成花纹设计稿`

### 9.2 结果区

每张设计稿卡片展示：

- 设计稿图片
- 变体名称
- 设计说明
- 操作：
  - 保存/收藏
  - 作为成衣面料继续生成
  - 再生成相似方向

---

## 10. 工程改造点

### 10.1 后端

| 文件 | 改造 |
|------|------|
| `src/ai_fashion_house/agents/fabric_weaver_agent/prompts.py` | 新增 Fabric DNA、变体规划、生图 prompt |
| `src/ai_fashion_house/agents/fabric_weaver_agent/tools.py` | 新增 `analyze_fabric_dna`、`generate_pattern_variation_images` |
| `src/ai_fashion_house/agents/fabric_weaver_agent/workflow.py` | 新增 `run_pattern_variation_generation` |
| `src/ai_fashion_house/web/api.py` | 新增 `FabricPatternVariationsBody` 与路由 |
| `src/ai_fashion_house/web/workflows.py` | 新增 `run_fabric_pattern_variations` |
| `src/ai_fashion_house/constants/workflows.py` | 新增 complete event / phase 常量 |
| `src/ai_fashion_house/services/billing.py` | 新增或复用图片生成计费项 |
| `src/ai_fashion_house/utils/library.py` | 支持 `phase=pattern_variations` metadata |

### 10.2 前端

| 文件 | 改造 |
|------|------|
| `ui/src/pages/PanoramaWeaver/index.jsx` | 新增模式切换、表单与结果区 |
| `ui/src/constants/workflows.js` | 新增 event 常量与 phase 判断 |
| `ui/src/i18n/locales/zh.json` / `en.json` | 新增文案 |
| `ui/src/pages/LibraryPage/index.jsx` | 支持花纹设计稿分类、排序与操作 |
| `ui/src/lib/billingLabels.js` | 如新增计费项则加标签 |

### 10.3 测试

建议新增：

- `tests/test_fabric_pattern_variation_prompts.py`
  - 确认 prompt 要求生成新 motif
  - 确认 prompt 禁止复制原花型
  - 确认材质 DNA 保留规则存在
- `tests/test_api_workflows.py`
  - 校验空图片报错
  - 校验 `variation_count` 范围
  - 校验 `fabric_color`
- 前端手测：
  - 图片上传
  - SSE 进度
  - 结果展示
  - 作品库回看

---

## 11. MVP 实施计划

### Phase 1：后端能力闭环

- 新增 prompt 与 workflow
- 输入 1 张图，固定生成 4 张花纹设计稿
- SSE 输出进度、解析报告、图片 artifact
- 保存到作品库

### Phase 2：前端模式接入

- Panorama Weaver 增加“花纹变体设计”模式
- 完成上传、设计方向、生成、结果展示
- 支持从结果图进入“成衣效果图”

### Phase 3：质量增强

- 增加变体策略
- 支持颜色/Pantone
- 输出每张图的设计说明
- 增加作品库筛选

### Phase 4：生产化增强

- 无缝循环纹样
- repeat unit 标注
- 工艺参数摘要
- 相似版权风险提示
- 批量系列生成

---

## 12. 质量标准

一张合格的花纹变体设计稿应满足：

1. 看起来是布料平铺图，而不是海报、插画、墙纸或成衣照片。
2. 与参考图共享材质语言，例如蕾丝、网纱、刺绣、提花、印花等。
3. 花型 identity 明显不同，不是原图轻微挪动、裁剪或复制。
4. 线迹粗细、镂空密度、透明层次与参考图在同一合理区间。
5. 具有可制造感，重复节奏清楚，不出现不可解释的糊状纹理。
6. 用户指定的方向被清晰体现。

---

## 13. 风险与对策

| 风险 | 表现 | 对策 |
|------|------|------|
| 模型复制原图 | 输出过于接近参考花型 | prompt 明确 `new motif`，规划阶段要求差异点 |
| 材质丢失 | 变成普通印花或插画 | Fabric DNA 强约束材质、工艺、密度 |
| 不是布料平铺 | 出现模特、房间、海报构图 | 生图 prompt 固定 flat textile swatch view |
| 无法生产 | 纹样太复杂或物理不合理 | 加入 manufacturable textile design 规则 |
| 用户误解为可投产文件 | 直接拿去打样失败 | UI 标注为“设计稿”，非 CAD/刺绣机文件 |
| 版权相似性 | 与客户原样或市场图案过近 | 中长期加入相似度检测与风险提示 |

---

## 14. 推荐命名

中文：

- 面料花纹变体
- 花纹变体设计
- 面料系列设计
- 布料花样扩展

英文：

- Fabric Pattern Variations
- Textile Pattern Variations
- Fabric Design Variants
- Pattern Studio

推荐产品命名：

> **花纹变体设计 / Fabric Pattern Variations**

它比“换花纹”更专业，也能覆盖蕾丝、提花、印花、网纱等不同面料类型。

---

## 15. 小结

该功能应作为 `fabric_weaver` 的新增 phase 落地：复用现有图片上传、面料解析、SSE、作品库和计费框架，但新增独立的 Fabric DNA 分析、变体规划与新花纹生图 prompt。

MVP 的成功标准是：用户上传一张布料图后，能稳定得到 4 张“材质相似、花型不同、可用于提案讨论”的面料设计稿，并能将其中任意一张继续用于现有成衣效果图流程。
