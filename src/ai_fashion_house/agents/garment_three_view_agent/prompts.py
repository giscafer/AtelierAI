"""Prompts for garment three-view image generation."""

OUTPUT_COUNT = 2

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


def get_front_view_prompt() -> str:
    """Return the img2img prompt for a single front-view hollow garment."""
    return (
        f"{_COMMON_CLEANUP}"
        "画面仅包含一张正面视角 (straight-on front view) 的立体镂空服装图，"
        "居中展示，无其他视角。"
    )


def get_three_view_sheet_prompt() -> str:
    """Return the img2img prompt for front/side/back in one composite sheet."""
    return (
        f"{_COMMON_CLEANUP}"
        "若提供了第二张参考图（已生成的正面镂空效果图），"
        "三视图必须与之间风格、面料、不透明度与镂空效果完全一致。"
        "在同一张图里同时展示正面、侧面、背面三个视角 "
        "(front view, side profile view, back view in one single image)。"
        "三个视角从左到右水平排列，等间距对齐、比例一致、高度对齐。"
        "每个视角都必须是与正面图相同的写实立体服装外轮廓渲染，"
        "禁止线稿、禁止人体轮廓、禁止只有中间一个视角有面料而其他视角是线描。"
    )


def get_image_prompt(index: int) -> str:
    """Return the prompt for output image 1 (front) or 2 (three-view sheet)."""
    if index == 1:
        return get_front_view_prompt()
    if index == 2:
        return get_three_view_sheet_prompt()
    raise ValueError(f"Unsupported image index: {index}")
