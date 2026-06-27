def get_fabric_analysis_prompt() -> str:
    return (
        "你是一位顶级时装视觉导演与面料解析专家。"
        "请仔细分析用户上传的「蕾丝花样细节与人体对比图」，提取以下信息：\n"
        "1. 蕾丝花纹的实际大小（相对于人体的比例关系）\n"
        "2. 镂空密度与分布特征\n"
        "3. 边缘形态（ scalloped / straight / floral 等）\n"
        "4. 蕾丝质感（细腻度、透明度、层次）\n"
        "5. 建议的成衣款式与廓形\n\n"
        "请用结构化中文输出分析结果，供后续成衣效果图生成使用。"
    )


def get_garment_image_prompt(fabric_analysis: str, variation: int) -> str:
    variations = [
        "front-facing editorial pose, full body",
        "three-quarter angle, walking pose",
        "close-up upper body with subtle movement",
        "dramatic side profile, elongated silhouette",
    ]
    pose = variations[(variation - 1) % len(variations)]
    return (
        f"High fashion editorial photograph of a model wearing a garment made from the exact lace fabric described below. "
        f"Minimalist aesthetic, luxury fashion magazine cover quality. "
        f"Clean solid-color or geometric light-and-shadow studio background. "
        f"Soft natural diffuse lighting. "
        f"CRITICAL: reproduce the lace pattern size, density, edge morphology, and texture at 1:1 scale as analyzed. "
        f"Pose: {pose}.\n\n"
        f"Fabric analysis:\n{fabric_analysis}"
    )


def get_scene_video_prompt(scene_description: str) -> str:
    return (
        f"Cinematic fashion film, 4K quality, cinematic lighting. "
        f"The model wearing the lace garment moves naturally in this scene: {scene_description}. "
        f"Maintain the exact lace pattern, scale, and texture from the reference image. "
        f"Smooth camera movement, high-end editorial production value."
    )

