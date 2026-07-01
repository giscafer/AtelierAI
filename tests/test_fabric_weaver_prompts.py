from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    get_editorial_grid_prompt,
    get_garment_image_prompt,
)


def test_garment_prompt_without_recolor_preserves_original_color_rule():
    prompt = get_garment_image_prompt("analysis", 1)
    assert "no arbitrary recoloring" in prompt
    assert "FABRIC RECOLOR" not in prompt


def test_garment_prompt_with_recolor_includes_target_color():
    prompt = get_garment_image_prompt(
        "analysis",
        1,
        recolor_fabric=True,
        fabric_color="#FF3366",
    )
    assert "FABRIC RECOLOR" in prompt
    assert "#FF3366" in prompt
    assert "Recolor the fabric textile" in prompt


def test_editorial_grid_prompt_with_recolor_includes_target_color():
    prompt = get_editorial_grid_prompt(
        "analysis",
        recolor_fabric=True,
        fabric_color="#112233",
    )
    assert "FABRIC RECOLOR" in prompt
    assert "#112233" in prompt
