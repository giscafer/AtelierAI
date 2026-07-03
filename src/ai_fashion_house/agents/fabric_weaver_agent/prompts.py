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


def get_pattern_variation_plan_prompt(
    fabric_dna: str,
    design_direction: str,
    *,
    variant_count: int = 2,
) -> str:
    return (
        "You are a senior textile design director planning distinct fabric pattern drafts.\n\n"
        "## Task\n"
        f"Based on the Fabric DNA and the user's design direction below, plan exactly {variant_count} "
        "different textile pattern draft directions. Each will be rendered as a separate flat swatch image.\n\n"
        "## User design direction (mandatory — follow strictly)\n"
        f"{design_direction.strip()}\n\n"
        "## Planning rules\n"
        "1. Preserve material construction, thread hierarchy, openwork density range, and style language.\n"
        "2. Each variation must interpret the SAME user direction differently — not unrelated styles.\n"
        "3. Do NOT copy the reference motif exactly; create NEW designs within the user's direction.\n"
        "4. Flat textile swatch only — no garment, model, or room scene.\n"
        "5. Each brief must be concrete (motif type, layout, density) in one or two English sentences.\n\n"
        "## Fabric DNA\n"
        f"{fabric_dna}\n\n"
        "## Required output format (Markdown, exact headings)\n"
        + "\n".join(
            f"### Variation {index}\n<one concise English brief>"
            for index in range(1, variant_count + 1)
        )
    )


def parse_pattern_variation_plan(
    plan_text: str,
    *,
    variant_count: int = 2,
    design_direction: str = "",
) -> list[str]:
    """Extract variant briefs from planner output."""
    fallbacks = [
        f"Primary interpretation of the user direction: {design_direction.strip()}",
        f"Alternate interpretation of the user direction with distinct motif details: {design_direction.strip()}",
    ][:variant_count]
    if not plan_text.strip():
        return fallbacks

    heading_prefix = "variation "
    result: list[str] = []
    current_index: int | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal current_index, buffer
        if current_index is not None and buffer:
            text = " ".join(line.strip() for line in buffer if line.strip())
            if text:
                while len(result) <= current_index:
                    result.append("")
                result[current_index] = text
        buffer = []

    for raw_line in plan_text.splitlines():
        line = raw_line.strip()
        if line.startswith("###"):
            flush()
            heading = line.lstrip("#").strip().lower().rstrip(":")
            if heading.startswith(heading_prefix):
                suffix = heading[len(heading_prefix) :].strip()
                if suffix.isdigit():
                    current_index = int(suffix) - 1
                    continue
            current_index = None
            continue
        if current_index is not None and line:
            buffer.append(line)
    flush()

    merged: list[str] = []
    for index in range(variant_count):
        brief = result[index].strip() if index < len(result) else ""
        merged.append(brief or fallbacks[index])
    return merged


def get_pattern_variation_image_prompt(
    fabric_dna: str,
    design_direction: str = "",
    *,
    variant_brief: str = "",
    variant_index: int = 1,
    total_variants: int = 1,
    recolor_fabric: bool = False,
    fabric_color: str = "",
    fabric_pantone: str = "",
) -> str:
    has_direction = _has_extra_constraints(design_direction)
    recolor_block = _build_pattern_recolor_block(
        recolor_fabric,
        fabric_color,
        fabric_pantone,
        has_design_direction=has_direction,
    )
    direction_block = ""
    if has_direction:
        direction_block = (
            f"\n\n## User design direction (mandatory)\n{design_direction.strip()}"
        )
    variant_block = ""
    if variant_brief.strip():
        variant_block = f"\n\n## This variation ({variant_index} of {total_variants})\n{variant_brief.strip()}"

    if recolor_fabric and not has_direction:
        task = (
            "TASK: Generate ONE flat textile pattern swatch image — a fabric design draft recolored "
            "to the mandatory target color below.\n\n"
            "## REFERENCE IMAGE USAGE\n"
            "Use the attached reference for material DNA, pattern structure, openwork density, and craft finish.\n"
            "Recolor the textile to the target color while preserving pattern geometry, repeat scale, "
            "and edge morphology.\n"
        )
        motif_rule = (
            "Preserve the reference pattern layout and motif structure; change ONLY the textile color "
            "to the mandatory target."
        )
    else:
        task = (
            "TASK: Generate ONE flat textile pattern swatch image — a new fabric design draft.\n\n"
            "## REFERENCE IMAGE USAGE (CRITICAL)\n"
            "The attached reference image(s) are for MATERIAL DNA ONLY — craft type, thread hierarchy, "
            "openwork density, transparency, and tactile finish.\n"
            "- DO NOT copy the reference motif, flower shapes, or exact repeat layout.\n"
            "- Generate a NEW design following the user design direction.\n"
        )
        motif_rule = (
            "Create a NEW motif that fulfills the user design direction and this variation brief. "
            "Do NOT reproduce the reference motif."
        )

    color_rule = (
        "Apply the mandatory target textile color from FABRIC RECOLOR; ignore original reference hue."
        if recolor_fabric
        else "Keep the textile color system close to the reference unless the user direction specifies otherwise."
    )

    preamble = ""
    if recolor_fabric:
        color = fabric_color.strip()
        pantone = fabric_pantone.strip()
        pantone_line = f"Pantone TCX reference: {pantone}\n" if pantone else ""
        preamble = (
            "## COLOR AUTHORITY (READ FIRST)\n"
            f"{pantone_line}"
            f"Target textile color: {color} (hex). This is mandatory for the output swatch.\n\n"
        )

    return (
        preamble
        + task
        + "\n## OUTPUT RULES\n"
        "- Single flat textile swatch, evenly lit, 1:1 square composition filling the frame.\n"
        "- No labels, captions, mockup frames, garment, model, mannequin, or room scene.\n"
        "- Must look like a manufacturable textile pattern draft.\n"
        f"- {motif_rule}\n"
        f"- {color_rule}\n"
        f"{variant_block}"
        f"{direction_block}\n\n"
        "## Fabric DNA from reference\n"
        f"{fabric_dna}"
        f"{recolor_block}\n\n"
        "FINAL CHECK: Wrong if it shows a garment/model, copies the reference motif when redesign "
        "was requested, or ignores the user design direction."
    )


def _build_pattern_recolor_block(
    recolor_fabric: bool,
    fabric_color: str,
    fabric_pantone: str = "",
    *,
    has_design_direction: bool = False,
) -> str:
    if not recolor_fabric:
        return ""
    color = fabric_color.strip()
    pantone_line = ""
    pantone = fabric_pantone.strip()
    if pantone:
        pantone_line = f"- Pantone TCX reference: **{pantone}**\n"
    if has_design_direction:
        return (
            "\n\n## FABRIC RECOLOR\n"
            f"{pantone_line}"
            f"- Target textile color: **{color}** (hex)\n"
            "- Apply this color to the textile unless the user design direction specifies otherwise.\n"
            "- Preserve pattern geometry, openwork density, and material finish unless direction allows changes.\n"
        )
    return (
        "\n\n## FABRIC RECOLOR (MANDATORY)\n"
        f"{pantone_line}"
        f"- Target textile color: **{color}** (hex)\n"
        "- Recolor ONLY the fabric textile — preserve pattern geometry, repeat unit, scale, "
        "openwork density, and edge morphology.\n"
    )


def get_fabric_dna_prompt() -> str:
    return (
        "你是一位高级面料设计总监与纺织工艺分析师。"
        "请分析用户上传的布料参考图，提取可迁移到新花纹设计中的 Fabric DNA。"
        "本任务不是复刻原图，而是为生成同材质语境、可重新设计花型细节的新设计稿做准备。\n\n"
        "## 1. 必须保留的工艺特征（Material DNA — 不可丢失）\n"
        "- 面料类型：蕾丝 / 网纱 / 刺绣 / 提花 / 印花 / 针织等\n"
        "- 基底结构：网底、透空、实心绣区、层叠关系\n"
        "- 线迹粗细层级：主骨架线、填充线、细节纹理的相对粗细\n"
        "- 透空/镂空密度范围与透明层次\n"
        "- 触感与光泽：哑光、半光、立体绣、高光点缀等\n"
        "- 花型物理尺度与 repeat unit 的大致尺寸/比例区间\n\n"
        "## 2. 风格语言（Style Language — 应保持同一系列感）\n"
        "- 整体风格气质：浪漫 / 现代 / 巴洛克 / 极简 / 田园 等\n"
        "- 边缘与结构语言：scalloped / straight / vine / geometric 等\n"
        "- 排列节奏：直排、错位、对角、散点、边框式等\n"
        "- 色彩体系与明暗层次\n\n"
        "## 3. 可以重新设计的视觉元素（Motif — 允许变化）\n"
        "- 花朵/叶片的具体轮廓、花瓣数、花型种类\n"
        "- 藤蔓走向、卷草形态、几何单元内部细节\n"
        "- 在保持风格语言前提下的疏密微调、边缘装饰细节\n\n"
        "## 4. 不应复制的内容\n"
        "- 不要要求复制原始花型的具体轮廓、独特组合或完全相同 repeat\n"
        "- 新设计应像同一类面料系列的「重新设计款」，而不是原图换色或轻微挪动\n\n"
        "请用 Markdown 输出，并包含独立的 `## Fabric DNA Spec` 英文段落。"
        "Fabric DNA Spec 必须包含以下字段（逐项填写）：\n"
        "- `material_construction`: fabric type and craft stack\n"
        "- `thread_hierarchy`: main vs fill line weights\n"
        "- `openwork_density`: void/solid ratio range\n"
        "- `style_language`: the series identity to preserve\n"
        "- `repeat_scale`: approximate motif/repeat size\n"
        "- `reference_motif_summary`: brief description of the CURRENT motif (to replace, not copy)\n"
        "- `motif_redesign_freedom`: what flower/pattern details may change while keeping style DNA\n"
        "- `forbidden_copy`: explicitly state do NOT reproduce the exact reference motif layout"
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


def get_model_scene_analysis_prompt() -> str:
    return (
        "你是一位顶级时装视觉导演与时尚照片修图分析师。"
        "请仔细分析用户上传的「时装模特照片」，提取用于定向换面料的可量化信息。\n\n"
        "## 0. 主服装结构判定（最高优先级 — 必须先做）\n"
        "在描述廓形之前，先判断主服装是 **一体式** 还是 **上下分体**：\n"
        "- **一体式 (one-piece)**：连衣裙 dress、连体裤 jumpsuit、连体裙 gown — "
        "上身与裙摆/裤腿为 **同一件** 连续服装，通常共用同一块主面料从肩/胸连续到裙摆。\n"
        "- **分体式 (separated)**：上衣+半裙、上衣+长裤、西装外套+下装等明显分离的两件或多件。\n"
        "**常见误判（必须避免）**：\n"
        "- 不要把 A 字连衣裙 / midi 蕾丝裙误判为「上衣 + 半裙」或「只换下半身」。\n"
        "- 不要把连体结构看成仅下半身为裙装、上半身为另一件上衣。\n"
        "- 若肩线到裙摆为同一件蕾丝/面料连续覆盖，必须判定为 one-piece dress。\n\n"
        "## 1. 人物与造型锚点\n"
        "- 发型、妆容、体态与身材比例（用于保持同一张时尚照片的场景连续性）\n\n"
        "## 2. 姿态与镜头\n"
        "- 站姿/走姿、四肢角度、视线方向\n"
        "- 机位高度、景别（全身/大半身）、透视与构图\n"
        "- 灯光方向、阴影形态、色温\n\n"
        "## 3. 主服装（将被替换面料的 **整件** 服装）\n"
        "- **结构类型**：one_piece_dress / one_piece_jumpsuit / top_and_skirt / top_and_pants / "
        "top_only / outerwear_layer / other（必选其一，并简述依据）\n"
        "- **品类与廓形**：连衣裙 / 半裙 / 长裤 / 上衣等；A 字 / 直筒 / 收腰；mini/midi/maxi\n"
        "- **覆盖范围（从哪到哪）**：例如「肩线—袖口—裙摆下摆」整件连体；不要只写下半身\n"
        "- **面料连续性**：bodice 与 skirt 是否同面料连续一片（是/否）\n"
        "- 结构细节：领型、袖型、开衩、层叠（区分主服装 vs 外搭围巾）\n"
        "- **原款面料花纹（将被完全替换）**：简述模特身上现有蕾丝/印花/提花的 motif 特征，"
        "供生图模型明确「只保留廓形与结构，不保留原花纹」\n"
        "- 遮挡说明：围巾、手袋、手臂等遮挡了哪些 **主服装** 区域（配饰本身不换）\n\n"
        "## 4. 必须原样保留的元素\n"
        "- 围巾、手袋、鞋履、首饰、胸针等所有 **配饰**（非主服装）\n"
        "- 背景、地面、环境道具\n"
        "- 整体场景氛围\n\n"
        "请用 **Markdown** 结构化中文输出，并包含独立的 `## Model Scene Spec` 英文段落。\n"
        "**Model Scene Spec 必须包含以下英文字段（逐项填写）：**\n"
        "- `garment_construction`: one_piece | separated_top_bottom | top_only | other\n"
        "- `primary_garment_type`: e.g. midi lace dress, A-line dress, blouse + skirt\n"
        "- `replacement_scope`: exact body coverage for textile swap "
        "(e.g. full dress from shoulders through midi hem as ONE garment)\n"
        "- `bodice_skirt_continuous`: yes | no\n"
        "- `do_not_replace`: list accessories and non-garment items to freeze\n"
        "- `misclassification_guard`: one sentence confirming this is NOT pants-only or skirt-only "
        "swap if the garment is a one-piece dress\n"
        "- `original_textile_to_discard`: describe the existing garment pattern/motif that must be "
        "fully replaced (not recolored)\n"
        "- `structure_to_preserve`: neckline, sleeves, silhouette, hem — garment construction only"
    )


def get_fabric_analysis_prompt_for_try_on() -> str:
    return (
        "你是一位顶级时装视觉导演与面料解析专家。"
        "请仔细分析用户上传的「布料参考图」（平铺或 draped swatch），"
        "为后续 **用该面料重新设计同款服装并替换模特身上的主服装** 做准备。"
        "这是 **面料花纹复刻 + 成衣换装** 任务："
        "保留模特服装的廓形与结构，但 **完全替换** 为参考布料的 motif、镂空间隙、纹理与颜色；"
        "不是创作新花型，也不是仅给原服装换色。\n\n"
        "## 1. 花纹几何与比例（最高优先级）\n"
        "- **Motif 身份**：描述单个花型/叶型的独特轮廓（花瓣数、藤蔓走向、几何单元），"
        "足以与相似蕾丝区分\n"
        "- **Repeat unit**：单个重复单元的宽高比、排列方式（直排/错位/对角）\n"
        "- **物理尺度**：单个花型相对常见参照的估计（如约 8–12cm 宽）\n"
        "- **镂空/透空占比**：稀疏/中等/密集（估算百分比）\n"
        "- **边缘形态**：scalloped / straight / vine 等\n"
        "- **线迹层级**：主骨架线 vs 填充细线的相对粗细\n\n"
        "## 2. 色彩与材质\n"
        "- 主色、辅色（尽量给出近似 hex）\n"
        "- 质感：蕾丝 / 刺绣 / 网纱 / 提花等\n"
        "- 光泽：哑光 / 半光\n\n"
        "## 3. Fabric Fidelity Spec（英文，供生图模型严格遵循）\n"
        "必须包含以下字段（逐项填写）：\n"
        "- `motif_identity`: unique description of the exact floral/geometric motif — "
        "not a generic 'lace pattern'\n"
        "- `repeat_unit`: size ratio and layout\n"
        "- `pattern_scale_rule`: do NOT enlarge or shrink when mapped onto the garment\n"
        "- `openwork_density`: exact void/solid ratio\n"
        "- `edge_morphology`: preserve exactly\n"
        "- `color_palette`: primary hex or color names from the swatch\n"
        "- `forbidden_substitution`: explicitly state do NOT invent a different floral print\n\n"
        "请用 **Markdown** 结构化中文输出，并包含独立的 `## Fabric Fidelity Spec` 英文段落。"
    )


def build_try_on_garment_structure_constraints(
    model_scene_spec: str,
    extra_constraints: str = "",
) -> str:
    """Compact silhouette notes for stage 1 — textile fidelity in main prompt takes priority."""
    parts = [
        "TRY-ON stage 1 — match target silhouette below. "
        "**Textile fidelity to the attached swatch always wins over silhouette styling.**",
        f"## Target silhouette\n{model_scene_spec.strip()}",
    ]
    if extra_constraints.strip():
        parts.append(extra_constraints.strip())
    return "\n\n".join(parts)


def get_try_on_flat_garment_prompt(
    fabric_analysis: str,
    extra_constraints: str = "",
    *,
    recolor_fabric: bool = False,
    fabric_color: str = "",
    fabric_pantone: str = "",
) -> str:
    """Generate a flat product-style garment image (no model) from fabric swatch."""
    has_constraints = _has_extra_constraints(extra_constraints)
    constraints_block = ""
    if extra_constraints.strip():
        constraints_block = f"\n\n## Target garment silhouette\n{extra_constraints.strip()}"
    recolor_block = _build_fabric_recolor_block(
        recolor_fabric,
        fabric_color,
        fabric_pantone,
        has_extra_constraints=has_constraints,
    )
    color_rule = (
        "5. **Color**: Recolor the fabric textile to the mandatory target color in FABRIC RECOLOR below; "
        "ignore original reference hue/value. Preserve transparency layers and tonal relationships within the textile.\n"
        if recolor_fabric and not has_constraints
        else (
            "5. **Color**: Apply the default target color in FABRIC RECOLOR below unless Target garment silhouette "
            "specifies a different color outcome. Preserve transparency layers within the textile.\n"
            if recolor_fabric
            else "5. **Color**: Match the swatch palette.\n"
        )
    )
    final_check = (
        "FINAL CHECK: The garment textile must show the mandatory recolored target color, not the "
        "original reference swatch color. Pattern fidelity still applies. Output is a clean isolated "
        "garment product shot — not a person wearing clothes."
        if recolor_fabric and not has_constraints
        else (
            "FINAL CHECK: Follow Target garment silhouette for the final color when specified. "
            "Output is a clean isolated garment product shot — not a person wearing clothes."
            if recolor_fabric and has_constraints
            else "FINAL CHECK: Output is a clean isolated garment product shot suitable as a virtual try-on "
            "garment reference — not a person wearing clothes."
        )
    )
    fabric_analysis_note = (
        "Note: when FABRIC RECOLOR is mandatory, treat color fields below as superseded; "
        "use them only for pattern geometry, scale, openwork, and texture.\n"
        if recolor_fabric and not has_constraints
        else ""
    )
    return (
        _build_color_authority_preamble(
            recolor_fabric, has_extra_constraints=has_constraints
        )
        + "TASK: Generate a **flat product photograph of a single garment only** — ghost mannequin or "
        "clean lay-flat style on a neutral studio background.\n\n"
        "## CRITICAL OUTPUT RULES\n"
        "- Show ONLY the garment (one piece of clothing).\n"
        "- **NO human model**, NO face, NO hands, NO runway, NO editorial scene.\n"
        "- Neutral light-gray or white background; even soft studio lighting.\n"
        "- The garment must use the EXACT fabric pattern/structure from the attached reference swatch.\n\n"
        "## NON-NEGOTIABLE FIDELITY RULES\n"
        "1. **Pattern identity**: Match motif, repeat unit, and geometry from the reference.\n"
        "2. **Pattern scale**: Same physical scale as the swatch — do NOT resize the pattern.\n"
        "3. **Openwork density**: Match void/solid ratio exactly when applicable.\n"
        "4. **Edge morphology & thread weight**: Preserve from reference.\n"
        f"{color_rule}\n"
        "## Fabric analysis (from reference)\n"
        f"{fabric_analysis_note}"
        f"{fabric_analysis}"
        f"{constraints_block}"
        f"{recolor_block}\n\n"
        f"{final_check}"
    )


def get_try_on_garment_design_prompt(
    fabric_analysis: str,
    model_scene_spec: str,
    extra_constraints: str = "",
) -> str:
    """Stage 1 prompt: same fabric-fidelity engine as garment renders, plus try-on silhouette."""
    return get_garment_image_prompt(
        fabric_analysis,
        variation=1,
        extra_constraints=build_try_on_garment_structure_constraints(
            model_scene_spec,
            extra_constraints,
        ),
        display_scene="runway",
    )


def _try_on_fabric_authority_block() -> str:
    return (
        "## FABRIC AUTHORITY (priority order)\n"
        "1. **Fabric analysis below** = ground truth from the original swatch "
        "(motif identity, repeat unit, scale, openwork gaps, edges, color).\n"
        "2. **Reference Image 2** = visual guide for how that textile appears on a garment body.\n"
        "3. If Image 2 drifted from the analysis, **correct toward the analysis** when compositing onto Image 1.\n"
        "Never preserve Image 1's original textile.\n"
    )


def _try_on_composite_not_recolor_rules() -> str:
    return (
        "## NOT A RECOLOR TASK (CRITICAL)\n"
        "Do NOT simply recolor, tint, or hue-shift the model's existing garment pattern in Image 1.\n"
        "The original lace/print on Image 1 must be **fully replaced** by the textile visible on the "
        "designed garment in Reference Image 2.\n"
        "Wrong: Image 1's floral layout kept, only hue matched.\n"
        "Correct: Image 1 pose/scene with garment textile matching Image 2's fabric pattern on the body.\n"
    )


def _try_on_composite_textile_rules() -> str:
    return (
        "## TEXTILE SOURCE (Reference Image 2 + fabric analysis)\n"
        "Copy the target textile onto the model's clothing in Image 1:\n"
        "1. **Motif identity**: Match fabric analysis and Image 2 — do NOT keep Image 1's motif.\n"
        "2. **Pattern scale**: Same physical scale as the swatch analysis — no zoom in/out on body.\n"
        "3. **Openwork / gaps**: Match void/solid ratio and net spacing from analysis exactly.\n"
        "4. **Edge morphology & thread weight**: Match swatch analysis and Image 2.\n"
        "5. **Color**: Match swatch analysis color palette.\n"
    )


def _try_on_composite_workflow() -> str:
    return (
        "## TWO-STAGE TRY-ON (Stage 2 — composite)\n"
        "Stage 1 already generated Reference Image 2: a garment designed from the fabric swatch, "
        "matching the cut in Model Scene Spec.\n"
        "**Your job now:** Replace the main garment textile on the model in Image 1 with the textile "
        "from the designed garment in Image 2. Keep pose, face, hair, makeup, accessories, background, "
        "and lighting from Image 1.\n\n"
        "- Reference Image 1 = **scene anchor** (pose, face, accessories, background — discard original textile)\n"
        "- Reference Image 2 = **designed garment anchor** (copy THIS textile pattern onto Image 1's garment shape)\n"
    )


def _try_on_garment_scope_compact() -> str:
    return (
        "## Garment scope\n"
        "Follow Model Scene Spec `garment_construction`, `replacement_scope`, and `structure_to_preserve`.\n"
        "- One-piece dress: the **full dress** (bodice through hem) gets Image 2 textile, not lower body only.\n"
        "- Do not add pants/trousers. Keep accessories unchanged.\n"
        "- Discard `original_textile_to_discard` from Image 1; Image 2 textile must fully replace it.\n"
    )


def get_try_on_composite_prompt(
    model_scene_analysis: str,
    fabric_analysis: str,
    extra_constraints: str = "",
    *,
    mode: str = "standard",
) -> str:
    constraints_block = ""
    if extra_constraints.strip():
        constraints_block = (
            f"\n\n## Director's additional constraints\n{extra_constraints.strip()}"
        )

    if mode == "safety_minimal":
        return (
            "Fashion try-on composite (stage 2): replace the main garment on the model in Image 1 "
            "with the textile from the designed garment in Image 2. Same cut, new pattern from Image 2. "
            "NOT a recolor of Image 1's original pattern.\n"
            "Keep pose, background, and accessories. If one-piece dress: full dress, not skirt-only.\n\n"
            f"## Model Scene Spec\n{model_scene_analysis}\n\n"
            f"## Fabric Fidelity Spec\n{fabric_analysis}"
            f"{constraints_block}"
        )

    if mode == "conservative":
        return (
            "Fashion editorial try-on composite (stage 2). Transfer Image 2 garment textile onto Image 1 model. "
            "Preserve scene, pose, and accessories.\n\n"
            f"{_try_on_composite_not_recolor_rules()}\n"
            f"{_try_on_fabric_authority_block()}\n"
            f"{_try_on_composite_textile_rules()}\n"
            f"{_try_on_composite_workflow()}\n"
            f"{_try_on_garment_scope_compact()}\n"
            f"## Model Scene Spec\n{model_scene_analysis}\n\n"
            f"## Fabric analysis (ground truth from swatch)\n{fabric_analysis}"
            f"{constraints_block}"
        )

    return (
        f"{_try_on_composite_not_recolor_rules()}\n"
        f"{_try_on_fabric_authority_block()}\n"
        f"{_try_on_composite_textile_rules()}\n"
        f"{_try_on_composite_workflow()}\n"
        "TASK: Composite the designed garment textile (Image 2) onto the model scene (Image 1). "
        "Preserve photograph composition, pose, background, lighting, and all accessories.\n\n"
        f"{_try_on_garment_scope_compact()}\n"
        f"## Model Scene Spec\n{model_scene_analysis}\n\n"
        f"## Fabric analysis (ground truth from swatch)\n{fabric_analysis}"
        f"{constraints_block}\n\n"
        "FINAL CHECK: Wrong if (a) only Image 1's garment pattern was recolored, "
        "(b) Image 1's original motif/layout is still visible, "
        "(c) textile does not match the fabric analysis (motif, scale, gaps), or "
        "(d) a one-piece dress has new fabric only below the waist."
    )


def get_try_on_image_prompt(
    model_scene_analysis: str,
    fabric_analysis: str,
    extra_constraints: str = "",
    *,
    mode: str = "standard",
) -> str:
    """Alias for stage-2 composite prompt (backward compatible)."""
    return get_try_on_composite_prompt(
        model_scene_analysis,
        fabric_analysis,
        extra_constraints,
        mode=mode,
    )
