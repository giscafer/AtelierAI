def get_fabric_analysis_prompt() -> str:
    return (
        "你是一位顶级时装视觉导演与面料解析专家。"
        "请仔细分析用户上传的「面料花样细节与人体对比图」（可能包含 1–2 张参考图），提取以下可量化信息：\n\n"
        "## 1. 花纹几何与比例（最高优先级）\n"
        "- 单个花型/单元格的物理尺寸（相对人体部位：如相对手指宽度、胸围宽度、肩宽的比例）\n"
        "- 花纹重复单元（repeat unit）的宽高比与排列方式（直线排列/对角/错位）\n"
        "- 镂空/透空面积占比（稀疏/中等/密集，估算百分比范围；若无镂空则标注为实心或半透）\n"
        "- 边缘形态：scalloped / straight / floral vine / geometric 等\n"
        "- 线迹粗细层级：主骨架线 vs 填充细线的相对粗细\n\n"
        "## 2. 色彩与材质\n"
        "- 主色、辅色、透明度层次\n"
        "- 质感：棉质 / 刺绣 / 水溶 / 网纱叠加 / 提花 / 印花等\n"
        "- 光泽：哑光 / 半光 / 高光点缀\n\n"
        "## 3. 成图约束摘要\n"
        "- 输出一段 **Fabric Fidelity Spec**（英文，供图像模型严格遵循），明确写清：\n"
        "  * pattern scale must NOT be enlarged or reduced\n"
        "  * do NOT substitute a different fabric motif or print\n"
        "  * preserve openwork density (if any) and edge morphology exactly\n\n"
        "请用 **Markdown** 结构化中文输出，并包含独立的 `## Fabric Fidelity Spec` 英文段落。"
    )


def _build_fabric_recolor_block(recolor_fabric: bool, fabric_color: str) -> str:
    if not recolor_fabric:
        return ""
    color = fabric_color.strip()
    return (
        "\n\n## FABRIC RECOLOR (DIRECTOR OVERRIDE)\n"
        f"- Target textile color: **{color}** (hex)\n"
        "- Recolor ONLY the fabric textile — preserve pattern geometry, repeat unit, "
        "scale, openwork density, and edge morphology exactly.\n"
        "- Do NOT change the background, skin tones, or unrelated styling colors.\n"
    )


def get_garment_image_prompt(
    fabric_analysis: str,
    variation: int,
    extra_constraints: str = "",
    *,
    recolor_fabric: bool = False,
    fabric_color: str = "",
) -> str:
    variations = [
        "front-facing editorial pose, full body, garment clearly visible from neckline to hem",
        "three-quarter angle, walking pose, fabric pattern readable on bodice and skirt",
    ]
    pose = variations[(variation - 1) % len(variations)]
    constraints_block = ""
    if extra_constraints.strip():
        constraints_block = (
            f"\n\n## Director's additional constraints\n{extra_constraints.strip()}"
        )
    recolor_block = _build_fabric_recolor_block(recolor_fabric, fabric_color)
    color_rule = (
        "6. **Color**: Recolor the fabric textile to the target color in FABRIC RECOLOR below; "
        "preserve transparency layers and tonal relationships within the textile.\n"
        if recolor_fabric
        else "6. **Color**: Match hue, value, and transparency; no arbitrary recoloring unless specified below.\n"
    )
    return (
        "TASK: Generate a high-fashion editorial photograph. The garment MUST use the EXACT fabric "
        "shown in the attached reference image(s) — this is a fabric fidelity task, NOT a creative re-interpretation.\n\n"
        "## NON-NEGOTIABLE FIDELITY RULES\n"
        "1. **Pattern identity**: The fabric motif, repeat unit, and geometry must match the reference — "
        "do NOT invent a new floral/geometric/print design.\n"
        "2. **Pattern scale**: Reproduce the SAME physical scale as the reference (relative to the model's body). "
        "Do NOT zoom in, zoom out, or resize the pattern.\n"
        "3. **Openwork density**: Match the exact ratio of solid vs void areas (when applicable); "
        "do NOT make the textile sparser or denser.\n"
        "4. **Edge morphology**: Preserve scalloped/straight/vine edges exactly as in the reference.\n"
        "5. **Thread weight & texture**: Match line thickness hierarchy and material finish (matte/sheer/gloss).\n"
        f"{color_rule}"
        "7. The fabric must read as the SAME textile swatch applied to a garment — not a similar fabric, not an inspired-by variant.\n\n"
        "## Scene & styling\n"
        "- Minimalist aesthetic, luxury fashion magazine cover quality\n"
        "- Clean solid-color or geometric light-and-shadow studio background\n"
        "- Soft natural diffuse lighting\n"
        f"- Pose: {pose}\n\n"
        "## Fabric analysis (from reference)\n"
        f"{fabric_analysis}"
        f"{constraints_block}"
        f"{recolor_block}\n\n"
        "FINAL CHECK: If the output fabric would be mistaken for a different swatch, the image is incorrect. "
        "Prioritize textile fidelity over pose drama."
    )


def _build_garment_subject_description(
    fabric_analysis: str,
    extra_constraints: str = "",
) -> str:
    """Derive the common subject line for editorial grid generation."""
    subject = (
        "A high-fashion garment constructed from the EXACT fabric shown in the attached "
        "reference image(s), matching the analyzed motif, scale, and texture."
    )
    if extra_constraints.strip():
        subject = f"{subject} Style notes: {extra_constraints.strip()}"
    return subject


def get_editorial_grid_prompt(
    fabric_analysis: str,
    extra_constraints: str = "",
    *,
    recolor_fabric: bool = False,
    fabric_color: str = "",
) -> str:
    """Four-panel fashion editorial grid layout (image variation 2)."""
    subject = _build_garment_subject_description(fabric_analysis, extra_constraints)
    constraints_block = ""
    if extra_constraints.strip():
        constraints_block = (
            f"\n\n## Director's additional constraints\n{extra_constraints.strip()}"
        )
    recolor_block = _build_fabric_recolor_block(recolor_fabric, fabric_color)
    color_rule = (
        "3. Recolor the fabric textile to the target color in FABRIC RECOLOR below; "
        "preserve transparency layers within the textile.\n"
        if recolor_fabric
        else "3. Match openwork density (if any), edge morphology, thread weight, and color exactly.\n"
    )
    return (
        "Fashion Editorial Grid Layout Prompt\n\n"
        "[Universal Structure & Layout] A cohesive four-panel fashion editorial grid layout, "
        "arranged in a clean 2x2 matrix. No margins between images.\n\n"
        "[Visual Style & Lighting] Minimalist and sophisticated aesthetic. High-fashion, muted "
        "color palette (monochromatic, whites, greys). Cinematic studio lighting, featuring "
        "distinct, sharp geometric shadows (e.g., window pane shadow or grid pattern) cast on "
        "some backgrounds. The other backgrounds should be clean, contrasting grey and white "
        "surfaces, including smooth concrete texture.\n\n"
        f"[Common Subject Description] {subject}\n\n"
        "[Specific Panel Content (Composition & Mood)]\n"
        "Top-Left: Front full-length shot of the model wearing the fashion item, standing "
        "centered and posed formally. Set against a clean light grey studio background.\n"
        "Top-Right: Three-quarter rear-view shot of the model. Focus on a unique design feature "
        "(e.g., dramatic open-back, a short hemline variation, complex strapping, or a different "
        "garment from the same collection). Set against a high-key plain white wall for sharp contrast.\n"
        "Bottom-Left: High-detail, tightly-cropped close-up on the intricate fabric and texture "
        "(e.g., fine embroidery, jacquard, openwork, or a specific neckline structure). The framing should "
        "be focused, emphasizing the craftsmanship. Set against a contrasting cool-toned, textured "
        "background like a textured concrete wall or geometric block.\n"
        "Bottom-Right: Three-quarter side-profile or full-body shot of the model in motion or in "
        "an unconventional pose. Introduce dramatic atmosphere using a darker background (e.g., "
        "charcoal grey or dark blue) with a dynamic geometric light shadow (e.g., an elongated "
        "gridded shadow pattern).\n\n"
        "## NON-NEGOTIABLE FIDELITY RULES (apply to ALL four panels)\n"
        "1. The fabric motif, repeat unit, and geometry must match the reference — "
        "do NOT invent a new pattern.\n"
        "2. Reproduce the SAME physical pattern scale as the reference on every panel.\n"
        f"{color_rule}"
        "4. Each panel shows the SAME textile applied to the garment — not a similar substitute.\n\n"
        "## Fabric analysis (from reference)\n"
        f"{fabric_analysis}"
        f"{constraints_block}"
        f"{recolor_block}\n\n"
        "FINAL CHECK: All four panels must depict the identical fabric swatch from the reference. "
        "Prioritize textile fidelity over dramatic variation between panels."
    )


def get_scene_video_prompt(scene_description: str) -> str:
    return (
        f"Cinematic fashion film, 4K quality, cinematic lighting. "
        f"The model wearing the garment moves naturally in this scene: {scene_description}. "
        f"Maintain the exact fabric pattern, scale, and texture from the reference image. "
        f"Smooth camera movement, high-end editorial production value."
    )
