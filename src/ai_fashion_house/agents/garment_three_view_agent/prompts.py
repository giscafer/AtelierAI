"""Prompts for garment three-view image generation."""

OUTPUT_COUNT = 1

_GARMENT_SILHOUETTE = (
    "只保留服装外轮廓与立体结构，呈现幽灵人台/隐形模特效果 (ghost mannequin effect)："
    "服装像自然悬挂的空壳，但严禁出现任何人体皮肤、头颈、手臂、腿、"
    "假人形体、人台支架或人体线稿轮廓。"
)

_HOLLOW_OPENINGS = (
    "镂空要求：领口、袖口、下摆等开口处需可见内部中空透视。"
    "若参考图面料本身不透明，仅通过开口处展现内部空间，"
    "不得把整块面料变透明或半透明。"
)

_FABRIC_FIDELITY = (
    "面料保真：严格保持参考图的颜色、图案、材质与不透明度；"
    "禁止人为增加或减少面料透明度，禁止改变面料厚薄与透光感。"
)

_RENDER_STYLE = (
    "渲染风格：写实产品图/3D 服装渲染，禁止线稿 (line art)、"
    "禁止时装插画人形、禁止技术制图线描、禁止只画轮廓线的平面图。"
)

_COMMON_CLEANUP = (
    "将参考图的背景、道具、人物与杂物全部去除，只保留衣服本身。"
    f"{_GARMENT_SILHOUETTE}"
    f"{_HOLLOW_OPENINGS}"
    f"{_FABRIC_FIDELITY}"
    f"{_RENDER_STYLE}"
    "纯白背景 (pure white background)。"
)


def _build_user_requirement_block(user_requirement: str) -> str:
    text = user_requirement.strip()
    if not text:
        return ""
    return (
        f"\n\n## 用户额外要求\n{text}\n"
        "在不违背面料保真、镂空规范与三视图排版要求的前提下，尽量满足以上要求。"
    )


def get_three_view_sheet_prompt(user_requirement: str = "") -> str:
    """Return the img2img prompt for front/side/back in one composite sheet."""
    return (
        f"{_COMMON_CLEANUP}"
        "在同一张图里同时展示正面、侧面、背面三个视角 "
        "(front view, side profile view, back view in one single image)。"
        "三个视角从左到右水平排列，等间距对齐、比例一致、高度对齐。"
        "每个视角都必须是相同的写实立体服装外轮廓渲染，"
        "禁止线稿、禁止人体轮廓、禁止只有中间一个视角有面料而其他视角是线描。"
        f"{_build_user_requirement_block(user_requirement)}"
    )


def get_image_prompt(index: int = 1, user_requirement: str = "") -> str:
    """Return the prompt for the three-view sheet output."""
    if index == 1:
        return get_three_view_sheet_prompt(user_requirement)
    raise ValueError(f"Unsupported image index: {index}")
