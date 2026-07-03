"""Prompts for garment CAD / technical flat sketch generation."""

from __future__ import annotations

import re

DEFAULT_NEGATIVE_PROMPT = (
    "3D shadow, realistic rendering, gradient textures, volumetric lighting, "
    "perspective distortion, photographic, color photo, shading, depth of field"
)

_ENGLISH_PROMPT_PATTERNS = (
    re.compile(
        r"(?:\*\*)?English\s+Prompt(?:\*\*)?\s*[:：]\s*(.+?)(?=(?:\*\*)?Negative\s+Prompt|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"(?:^|\n)#+\s*English\s+Prompt\s*\n+(.+?)(?=\n#+\s*Negative|\Z)",
        re.IGNORECASE | re.DOTALL,
    ),
)

_NEGATIVE_PROMPT_PATTERNS = (
    re.compile(
        r"(?:\*\*)?Negative\s+Prompt(?:\*\*)?\s*[:：]\s*(.+?)\Z",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"(?:^|\n)#+\s*Negative\s+Prompt\s*\n+(.+?)\Z",
        re.IGNORECASE | re.DOTALL,
    ),
)


def get_garment_cad_prompt(user_requirement: str) -> str:
    """Generate system prompt to convert user requirement into CAD image prompts."""
    requirement = user_requirement.strip()
    return (
        "你是一位顶级的服装制图专家与 AI 提示词工程师（Prompt Engineer）。\n"
        "你的任务是将用户的服装/面料设计构想，转化为用于图像生成模型（如 Midjourney / SD）的专业级制图提示词。\n\n"
        "## 1. 核心视觉风格约束（最高优先级）\n"
        "- **制图视角**：绝对的二维平面扁平化（2D Flat Projection）、工业或服装制图视角（Industrial Design Perspective），严禁任何 3D 渲染、立体透视和阴影。\n"
        "- **背景标准**：技术灰或纯白色的服装工程网格背景（Technical Grid / Blueprint Background）。\n"
        "- **线条形态**：极简主义（Minimalism），纯黑白矢量线稿（Pure Black and White Vector Line Art），轮廓线必须清晰、干净、无灰色渐变。\n"
        "- **标注规范**：根据需要包含垂直条带、尺寸线（Dimension Lines）或毫米级尺寸标注（如 90mm width mark）。\n\n"
        "## 2. 服装与面料泛化自适应\n"
        "- 识别用户输入的服装品类或面料类型（如蕾丝条带、面料印花花型、服装裁片、辅料配饰等）。\n"
        f"- 当前用户的核心服装/面料需求为：【 {requirement} 】\n\n"
        "## 3. 输出格式要求\n"
        "- 最终必须输出一段用于绘图模型的 **English Prompt** 与 **Negative Prompt**（负面提示词），确保精准控图。\n"
        "- 负面提示词中必须严防：3D shadow, realistic rendering, gradient textures, volumetric lighting。\n"
        "- 请严格使用以下格式（便于程序解析）：\n\n"
        "**English Prompt**: <one paragraph in English>\n\n"
        "**Negative Prompt**: <comma-separated negative terms in English>"
    )


def get_garment_cad_iteration_prompt(current_prompt: str, feedback: str) -> str:
    """Generate prompt to refine an existing CAD image prompt from user feedback."""
    return (
        "你是一位精通服装技术图纸修改的 AI 助手。用户对当前生成的服装美工图/工艺图提出了修改意见，"
        "你需要对原有的绘图提示词进行精准重构。\n\n"
        "## 1. 当前上下文分析\n"
        f"- **当前正在使用的绘图提示词**: {current_prompt.strip()}\n"
        f"- **用户下达的修改指令（如去掉某些样式）**: 【 {feedback.strip()} 】\n\n"
        "## 2. 修改策略与约束\n"
        "- **严禁大改**：必须保留原有的服装品类、网格背景、CAD 线条风格以及核心主体结构。\n"
        "- **元素剔除**：如果用户要求“去掉”某个元素（例如：翻页样式、边缘蕾丝、多余装饰），"
        "你需要在英文 Prompt 中移除相关正面修饰词，并在 **Negative Prompt** 或修饰词中显式排除。\n"
        "- **剔除参考语法**：针对翻页或卷角等意外元素，可善用 `without page curl`, `no dog-ear corners`, `flat flat edges` 等词汇进行对冲。\n\n"
        "## 3. 输出规范\n"
        "请直接输出修改优化后的新版英文 Prompt 与 强化后的 Negative Prompt。\n"
        "请严格使用以下格式（便于程序解析）：\n\n"
        "**English Prompt**: <one paragraph in English>\n\n"
        "**Negative Prompt**: <comma-separated negative terms in English>"
    )


def _clean_prompt_text(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^[`\"']+|[`\"']+$", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def parse_cad_prompt_response(text: str) -> tuple[str, str]:
    """Parse English Prompt and Negative Prompt from LLM output."""
    raw = (text or "").strip()
    if not raw:
        return "", DEFAULT_NEGATIVE_PROMPT

    positive = ""
    negative = ""

    for pattern in _ENGLISH_PROMPT_PATTERNS:
        match = pattern.search(raw)
        if match:
            positive = _clean_prompt_text(match.group(1))
            break

    for pattern in _NEGATIVE_PROMPT_PATTERNS:
        match = pattern.search(raw)
        if match:
            negative = _clean_prompt_text(match.group(1))
            break

    if not positive:
        if negative:
            positive = _clean_prompt_text(raw.split("Negative Prompt", 1)[0])
        else:
            positive = _clean_prompt_text(raw)

    if not negative:
        negative = DEFAULT_NEGATIVE_PROMPT

    return positive, negative


def format_cad_prompt_summary(
    *,
    user_requirement: str,
    compiled_prompt: str,
    negative_prompt: str,
    is_iteration: bool = False,
) -> str:
    """Format markdown summary for SSE text_response."""
    lines = [
        "## 服装美工图 · Prompt 编译结果",
        "",
        f"- **用户需求**：{user_requirement.strip()}",
    ]
    if is_iteration:
        lines.append("- **模式**：迭代修改")
    lines.extend([
        "",
        "### English Prompt",
        "",
        compiled_prompt.strip(),
        "",
        "### Negative Prompt",
        "",
        negative_prompt.strip(),
    ])
    return "\n".join(lines)
