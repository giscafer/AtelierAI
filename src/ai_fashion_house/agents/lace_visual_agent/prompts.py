def get_fabric_analysis_prompt() -> str:
    return (
        "你是一位顶级时装视觉导演与面料解析专家。"
        "请仔细分析用户上传的「蕾丝花样细节与人体对比图」（可能包含 1–2 张参考图），提取以下信息：\n"
        "1. 解析比例：仔细观察蕾丝花纹与人体的比例关系，准确提取花纹的实际大小、镂空密度和边缘形态。\n"
        "2. 视觉约束：极简主义审美 (Minimalist aesthetic)，高级时尚杂志排版感 (High fashion editorial style)。背景必须是干净的纯色或几何光影空间。\n"
        "3. 采用柔和的自然漫反射光 (Soft natural diffuse lighting)，必须 1:1 还原用户上传的蕾丝花纹大小与质感\n"
        "请用 **Markdown** 结构化中文输出分析结果（可使用标题、列表），供后续成衣效果图生成使用。"
    )


def get_garment_image_prompt(
    fabric_analysis: str,
    variation: int,
    extra_constraints: str = "",
) -> str:
    variations = [
        "front-facing editorial pose, full body",
        "three-quarter angle, walking pose",
        "close-up upper body with subtle movement",
        "dramatic side profile, elongated silhouette",
    ]
    pose = variations[(variation - 1) % len(variations)]
    constraints_block = ""
    if extra_constraints.strip():
        constraints_block = f"\n\nAdditional creative constraints from the director:\n{extra_constraints.strip()}"
    return (
        f"High fashion editorial photograph of a model wearing a garment made from the exact lace fabric described below. "
        f"Minimalist aesthetic, luxury fashion magazine cover quality. "
        f"Clean solid-color or geometric light-and-shadow studio background. "
        f"Soft natural diffuse lighting. "
        f"CRITICAL: reproduce the lace pattern size, density, edge morphology, and texture at 1:1 scale as analyzed. "
        f"Pose: {pose}.\n\n"
        f"Fabric analysis:\n{fabric_analysis}"
        f"{constraints_block}"
    )


def get_scene_video_prompt(scene_description: str) -> str:
    return (
        f"Cinematic fashion film, 4K quality, cinematic lighting. "
        f"The model wearing the lace garment moves naturally in this scene: {scene_description}. "
        f"Maintain the exact lace pattern, scale, and texture from the reference image. "
        f"Smooth camera movement, high-end editorial production value."
    )

