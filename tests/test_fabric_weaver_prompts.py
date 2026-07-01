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


def test_garment_prompt_with_recolor_includes_pantone_reference():
    prompt = get_garment_image_prompt(
        "analysis",
        1,
        recolor_fabric=True,
        fabric_color="#DCCDBC",
        fabric_pantone="12-1403",
    )
    assert "Pantone TCX reference" in prompt
    assert "12-1403" in prompt


def test_garment_prompt_with_casual_scene():
    prompt = get_garment_image_prompt("analysis", 1, display_scene="casual")
    assert "Everyday lifestyle" in prompt
    assert "NOT a runway" in prompt


def test_garment_prompt_with_office_scene():
    prompt = get_garment_image_prompt("analysis", 1, display_scene="office")
    assert "workplace" in prompt.lower()


def test_editorial_grid_prompt_with_casual_scene():
    prompt = get_editorial_grid_prompt("analysis", display_scene="casual")
    assert "lifestyle editorial" in prompt.lower()


def test_editorial_grid_prompt_with_recolor_includes_target_color():
    prompt = get_editorial_grid_prompt(
        "analysis",
        recolor_fabric=True,
        fabric_color="#112233",
    )
    assert "FABRIC RECOLOR" in prompt
    assert "#112233" in prompt
    assert "MANDATORY" in prompt
    assert "EVERY panel" in prompt
    assert "identical RECOLORED textile" in prompt


def test_editorial_grid_prompt_with_recolor_and_constraints_defers_to_director():
    prompt = get_editorial_grid_prompt(
        "analysis",
        "keep ivory bodice, recolor skirt only",
        recolor_fabric=True,
        fabric_color="#112233",
    )
    assert "DIRECTOR DEFAULT" in prompt
    assert "Director's additional constraints" in prompt
    assert "keep ivory bodice" in prompt
    assert "MANDATORY" not in prompt


def test_garment_prompt_with_recolor_without_constraints_is_mandatory():
    prompt = get_garment_image_prompt(
        "analysis",
        1,
        recolor_fabric=True,
        fabric_color="#AABBCC",
    )
    assert "COLOR AUTHORITY" in prompt
    assert "MANDATORY" in prompt
    assert "mandatory recolored target color" in prompt
