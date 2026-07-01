from ai_fashion_house.agents.fabric_weaver_agent.display_scenes import (
    get_garment_scene_styling,
    get_grid_visual_style,
    get_scene_pose_hint,
)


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


VARIATION_STRATEGY_LABELS: dict[str, str] = {
    "balanced": "",
    "botanical": "Emphasize botanical / floral rework with new flower and leaf structures.",
    "geometric": "Emphasize geometric or lattice reinterpretation of the motif language.",
    "sparse": "Emphasize sparser mesh and openwork with more negative space.",
    "edge": "Emphasize denser ornamental motifs and scalloped-edge structures.",
    "color": "Emphasize colorway variation while preserving material and craft DNA.",
}


def _format_variation_strategy(strategy: str) -> str:
    key = (strategy or "balanced").strip().lower()
    return VARIATION_STRATEGY_LABELS.get(key, "")


def get_fabric_dna_prompt() -> str:
    return (
        "你是一位高级面料设计总监与纺织工艺分析师。"
        "请分析用户上传的布料参考图，提取可迁移到新花纹设计中的 Fabric DNA。"
        "本任务不是复刻原图，而是为生成同材质语境、不同花纹 identity 的设计稿做准备。\n\n"
        "## 1. 必须保留的工艺特征\n"
        "- 面料类型：蕾丝 / 网纱 / 刺绣 / 提花 / 印花 / 针织等\n"
        "- 基底结构：网底、透空、实心绣区、层叠关系\n"
        "- 线迹粗细层级：主骨架线、填充线、细节纹理的相对粗细\n"
        "- 透空/镂空密度范围与透明层次\n"
        "- 触感与光泽：哑光、半光、立体绣、高光点缀等\n\n"
        "## 2. 可以变化的视觉元素\n"
        "- motif 主题：花朵、叶片、藤蔓、几何格、卷草、抽象图案等\n"
        "- repeat rhythm：直排、错位、对角、散点、边框式等\n"
        "- 疏密关系、花型大小层级、边缘节奏、色彩方案\n\n"
        "## 3. 不应复制的内容\n"
        "- 不要要求复制原始花型的具体轮廓、独特组合或完全相同 repeat\n"
        "- 新设计应像同一类面料系列，而不是原图的轻微改动\n\n"
        "请用 Markdown 输出，并包含独立的 `## Fabric DNA Spec` 英文段落，"
        "供图像模型生成新花纹设计稿使用。"
    )


def _has_extra_constraints(extra_constraints: str) -> bool:
    return bool(extra_constraints.strip())


def _build_color_authority_preamble(
    recolor_fabric: bool,
    *,
    has_extra_constraints: bool,
) -> str:
    if not recolor_fabric:
        return ""
    if not has_extra_constraints:
        return (
            "## COLOR AUTHORITY (READ FIRST)\n"
            "The director requires recoloring the garment textile to the target color in "
            "FABRIC RECOLOR below. This is mandatory for the entire output — including "
            "every panel in a four-panel editorial grid.\n"
            "- IGNORE original fabric hue/value from the reference image and from Fabric analysis.\n"
            "- Still preserve pattern geometry, repeat unit, scale, openwork density, and edge morphology.\n"
            "- Background, skin tones, and unrelated styling colors must NOT be recolored.\n\n"
        )
    return (
        "## COLOR AUTHORITY (READ FIRST)\n"
        "The director enabled fabric recoloring with a default target color in FABRIC RECOLOR below, "
        "and also provided additional constraints in Director's additional constraints.\n"
        "- Resolve the final garment color and styling outcome according to Director's additional constraints.\n"
        "- Use FABRIC RECOLOR as the default textile color only when constraints do not specify otherwise.\n\n"
    )


def _build_fabric_recolor_block(
    recolor_fabric: bool,
    fabric_color: str,
    fabric_pantone: str = "",
    *,
    has_extra_constraints: bool = False,
) -> str:
    if not recolor_fabric:
        return ""
    color = fabric_color.strip()
    pantone_line = ""
    pantone = fabric_pantone.strip()
    if pantone:
        pantone_line = f"- Pantone TCX reference: **{pantone}**\n"
    if not has_extra_constraints:
        return (
            "\n\n## FABRIC RECOLOR (MANDATORY — HIGHEST PRIORITY)\n"
            f"{pantone_line}"
            f"- Target textile color: **{color}** (hex)\n"
            "- Recolor ONLY the fabric textile on the garment — preserve pattern geometry, repeat unit, "
            "scale, openwork density, and edge morphology exactly.\n"
            "- The recolored textile must appear on the full garment render AND on every panel of a "
            "four-panel editorial grid. Do NOT revert to the reference swatch color in any panel.\n"
            "- Do NOT change the background, skin tones, or unrelated styling colors.\n"
        )
    return (
        "\n\n## FABRIC RECOLOR (DIRECTOR DEFAULT)\n"
        f"{pantone_line}"
        f"- Default target textile color: **{color}** (hex)\n"
        "- Apply this recolor to the garment textile unless Director's additional constraints "
        "specify a different color or styling outcome.\n"
        "- When constraints mention color, hue, dye, or palette, follow those constraints as the "
        "final authority over this default.\n"
        "- Preserve pattern geometry, repeat unit, scale, openwork density, and edge morphology "
        "unless constraints explicitly allow changes.\n"
    )


def get_pattern_variation_grid_prompt(
    fabric_dna: str,
    design_direction: str = "",
    *,
    variation_strategy: str = "balanced",
    recolor_fabric: bool = False,
    fabric_color: str = "",
    fabric_pantone: str = "",
) -> str:
    direction_block = ""
    if design_direction.strip():
        direction_block = (
            f"\n\n## User design direction\n{design_direction.strip()}"
        )
    strategy_block = ""
    strategy_hint = _format_variation_strategy(variation_strategy)
    if strategy_hint:
        strategy_block = f"\n\n## Variation strategy\n{strategy_hint}"
    has_constraints = _has_extra_constraints(design_direction)
    recolor_block = _build_fabric_recolor_block(
        recolor_fabric,
        fabric_color,
        fabric_pantone,
        has_extra_constraints=has_constraints,
    )
    color_rule = (
        "Apply the mandatory target textile color from FABRIC RECOLOR consistently across all four quadrants; "
        "ignore original reference hue/value."
        if recolor_fabric and not has_constraints
        else (
            "Apply the default target textile color from FABRIC RECOLOR across all quadrants unless "
            "user design direction specifies otherwise."
            if recolor_fabric
            else "Keep the textile color system close to the reference unless the user direction asks otherwise."
        )
    )
    return (
        _build_color_authority_preamble(
            recolor_fabric, has_extra_constraints=has_constraints
        )
        + "TASK: Generate ONE clean 2x2 textile pattern variation board as a single image.\n\n"
        "## BOARD LAYOUT\n"
        "- One square 1:1 image containing four equal quadrants in a 2x2 grid.\n"
        "- Each quadrant is a flat textile swatch view, evenly lit, filling its quadrant.\n"
        "- Use thin neutral separators or no visible margins; do not add labels, captions, numbers, "
        "mockup frames, UI chrome, paper texture, or annotations.\n\n"
        "## VARIATION RULES\n"
        "1. All four quadrants must preserve the same Fabric DNA from the reference fabric: "
        "material construction, tactile finish, thread hierarchy, transparency, and openwork density range.\n"
        "2. Each quadrant must show a DIFFERENT new motif identity and repeat rhythm.\n"
        "3. Do NOT copy the exact original motif, outline, repeat unit, or motif arrangement from the reference.\n"
        "4. The output must read as manufacturable textile pattern drafts, not posters, wallpaper, "
        "room scenes, garment renders, models, mannequins, or product photos.\n"
        "5. Keep all quadrants visually related as a fabric series while making the motif direction distinct.\n"
        f"6. {color_rule}\n\n"
        "## Quadrant directions\n"
        "- Top-left: botanical rework with a new floral or leaf structure.\n"
        "- Top-right: geometric or lattice-based reinterpretation.\n"
        "- Bottom-left: sparser mesh/openwork variation with more negative space.\n"
        "- Bottom-right: denser ornamental or scalloped-edge variation.\n\n"
        "## Fabric DNA from reference\n"
        f"{fabric_dna}"
        f"{direction_block}"
        f"{strategy_block}"
        f"{recolor_block}\n\n"
        "FINAL CHECK: The image is incorrect if it shows a garment/model, if all quadrants look identical, "
        "or if the motif is a direct copy of the reference. It is correct only when it is a single 2x2 board "
        "with four new textile pattern variations sharing the same fabric material DNA."
    )


def get_garment_image_prompt(
    fabric_analysis: str,
    variation: int,
    extra_constraints: str = "",
    *,
    recolor_fabric: bool = False,
    fabric_color: str = "",
    fabric_pantone: str = "",
    display_scene: str = "runway",
) -> str:
    pose = get_scene_pose_hint(display_scene, variation)
    has_constraints = _has_extra_constraints(extra_constraints)
    constraints_block = ""
    if has_constraints:
        constraints_block = (
            f"\n\n## Director's additional constraints\n{extra_constraints.strip()}"
        )
    recolor_block = _build_fabric_recolor_block(
        recolor_fabric,
        fabric_color,
        fabric_pantone,
        has_extra_constraints=has_constraints,
    )
    color_rule = (
        "6. **Color**: Recolor the fabric textile to the mandatory target color in FABRIC RECOLOR below; "
        "ignore original reference hue/value. Preserve transparency layers and tonal relationships within the textile.\n"
        if recolor_fabric and not has_constraints
        else (
            "6. **Color**: Apply the default target color in FABRIC RECOLOR below unless Director's "
            "additional constraints specify a different color outcome. Preserve transparency layers within the textile.\n"
            if recolor_fabric
            else "6. **Color**: Match hue, value, and transparency; no arbitrary recoloring unless specified below.\n"
        )
    )
    final_check = (
        "FINAL CHECK: The garment textile must show the mandatory recolored target color, not the "
        "original reference swatch color. Pattern fidelity still applies. Prioritize textile fidelity over pose drama."
        if recolor_fabric and not has_constraints
        else (
            "FINAL CHECK: Follow Director's additional constraints for the final color and styling outcome. "
            "If the output fabric would be mistaken for a different swatch in pattern structure, the image is incorrect."
            if recolor_fabric and has_constraints
            else "FINAL CHECK: If the output fabric would be mistaken for a different swatch, the image is incorrect. "
            "Prioritize textile fidelity over pose drama."
        )
    )
    return (
        _build_color_authority_preamble(
            recolor_fabric, has_extra_constraints=has_constraints
        )
        + "TASK: Generate a high-fashion editorial photograph. The garment MUST use the EXACT fabric "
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
        f"{get_garment_scene_styling(display_scene)}"
        f"- Pose: {pose}\n\n"
        "## Fabric analysis (from reference)\n"
        + (
            "Note: when FABRIC RECOLOR is mandatory, treat color fields below as superseded; "
            "use them only for pattern geometry, scale, openwork, and texture.\n"
            if recolor_fabric and not has_constraints
            else ""
        )
        + f"{fabric_analysis}"
        f"{constraints_block}"
        f"{recolor_block}\n\n"
        f"{final_check}"
    )


def _build_garment_subject_description(
    fabric_analysis: str,
    extra_constraints: str = "",
    *,
    recolor_fabric: bool = False,
    fabric_color: str = "",
    fabric_pantone: str = "",
) -> str:
    """Derive the common subject line for editorial grid generation."""
    has_constraints = _has_extra_constraints(extra_constraints)
    if recolor_fabric and not has_constraints:
        color_note = f"recolored to target color {fabric_color.strip()}"
        if fabric_pantone.strip():
            color_note = (
                f"recolored to Pantone TCX {fabric_pantone.strip()} ({fabric_color.strip()})"
            )
        subject = (
            "A high-fashion garment constructed from the reference fabric motif, scale, and texture, "
            f"with the textile {color_note} on every panel."
        )
    elif recolor_fabric and has_constraints:
        subject = (
            "A high-fashion garment constructed from the reference fabric motif, scale, and texture. "
            "Final color and styling follow Director's additional constraints, using the default "
            f"recolor target {fabric_color.strip()} only when constraints do not override it."
        )
    else:
        subject = (
            "A high-fashion garment constructed from the EXACT fabric shown in the attached "
            "reference image(s), matching the analyzed motif, scale, and texture."
        )
    if has_constraints:
        subject = f"{subject} Style notes: {extra_constraints.strip()}"
    return subject


def get_editorial_grid_prompt(
    fabric_analysis: str,
    extra_constraints: str = "",
    *,
    recolor_fabric: bool = False,
    fabric_color: str = "",
    fabric_pantone: str = "",
    display_scene: str = "runway",
) -> str:
    """Four-panel fashion editorial grid layout (image variation 2)."""
    has_constraints = _has_extra_constraints(extra_constraints)
    subject = _build_garment_subject_description(
        fabric_analysis,
        extra_constraints,
        recolor_fabric=recolor_fabric,
        fabric_color=fabric_color,
        fabric_pantone=fabric_pantone,
    )
    constraints_block = ""
    if has_constraints:
        constraints_block = (
            f"\n\n## Director's additional constraints\n{extra_constraints.strip()}"
        )
    recolor_block = _build_fabric_recolor_block(
        recolor_fabric,
        fabric_color,
        fabric_pantone,
        has_extra_constraints=has_constraints,
    )
    color_rule = (
        "3. **Color (mandatory)**: Recolor the garment textile to the target color in FABRIC RECOLOR on "
        "EVERY panel. Ignore original reference hue/value from Fabric analysis. "
        "All four panels must show the identical recolored textile.\n"
        if recolor_fabric and not has_constraints
        else (
            "3. **Color**: Apply the default target color in FABRIC RECOLOR unless Director's additional "
            "constraints specify a different final color outcome. Keep color consistent across all panels.\n"
            if recolor_fabric
            else "3. Match openwork density (if any), edge morphology, thread weight, and color exactly.\n"
        )
    )
    panel_color_note = (
        "\n[Recolor consistency] Every panel must depict the same mandatory recolored garment textile. "
        "Do NOT show the original reference swatch color in any quadrant.\n\n"
        if recolor_fabric and not has_constraints
        else (
            "\n[Color authority] Resolve final garment color per Director's additional constraints across all panels.\n\n"
            if recolor_fabric and has_constraints
            else "\n"
        )
    )
    final_check = (
        "FINAL CHECK: All four panels must depict the identical RECOLORED textile at the mandatory target color. "
        "Pattern structure must still match the reference. Original swatch colors must NOT appear."
        if recolor_fabric and not has_constraints
        else (
            "FINAL CHECK: All four panels must follow Director's additional constraints for the final color "
            "and styling outcome. Pattern fidelity still applies unless constraints allow changes."
            if recolor_fabric and has_constraints
            else "FINAL CHECK: All four panels must depict the identical fabric swatch from the reference. "
            "Prioritize textile fidelity over dramatic variation between panels."
        )
    )
    return (
        _build_color_authority_preamble(
            recolor_fabric, has_extra_constraints=has_constraints
        )
        + "Fashion Editorial Grid Layout Prompt\n\n"
        "[Universal Structure & Layout] A cohesive four-panel fashion editorial grid layout, "
        "arranged in a clean 2x2 matrix. No margins between images.\n\n"
        f"{get_grid_visual_style(display_scene)}"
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
        "gridded shadow pattern).\n"
        f"{panel_color_note}"
        "## NON-NEGOTIABLE FIDELITY RULES (apply to ALL four panels)\n"
        "1. The fabric motif, repeat unit, and geometry must match the reference — "
        "do NOT invent a new pattern.\n"
        "2. Reproduce the SAME physical pattern scale as the reference on every panel.\n"
        f"{color_rule}"
        "4. Each panel shows the SAME textile applied to the garment — not a similar substitute.\n\n"
        "## Fabric analysis (from reference)\n"
        "Note: when FABRIC RECOLOR is mandatory, treat color fields below as superseded; "
        "use them only for pattern geometry, scale, openwork, and texture.\n"
        f"{fabric_analysis}"
        f"{constraints_block}"
        f"{recolor_block}\n\n"
        f"{final_check}"
    )


def get_scene_video_prompt(scene_description: str) -> str:
    return (
        f"Cinematic fashion film, 4K quality, cinematic lighting. "
        f"The model wearing the garment moves naturally in this scene: {scene_description}. "
        f"Maintain the exact fabric pattern, scale, and texture from the reference image. "
        f"Smooth camera movement, high-end editorial production value."
    )
