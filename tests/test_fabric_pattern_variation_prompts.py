from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    get_fabric_dna_prompt,
    get_pattern_variation_grid_prompt,
)


def test_fabric_dna_prompt_requires_transferable_dna():
    prompt = get_fabric_dna_prompt()
    assert "Fabric DNA" in prompt
    assert "不应复制" in prompt
    assert "可以变化" in prompt


def test_pattern_variation_grid_prompt_requires_new_motif():
    prompt = get_pattern_variation_grid_prompt("lace mesh DNA")
    assert "DIFFERENT new motif identity" in prompt
    assert "Do NOT copy the exact original motif" in prompt
    assert "flat textile swatch" in prompt.lower() or "flat textile swatch view" in prompt


def test_pattern_variation_grid_prompt_preserves_material_dna():
    prompt = get_pattern_variation_grid_prompt("lace mesh DNA")
    assert "Fabric DNA" in prompt
    assert "material construction" in prompt
    assert "openwork density" in prompt


def test_pattern_variation_grid_prompt_includes_design_direction():
    prompt = get_pattern_variation_grid_prompt(
        "lace mesh DNA",
        "更现代几何花型",
        variation_strategy="geometric",
    )
    assert "更现代几何花型" in prompt
    assert "geometric or lattice" in prompt.lower()


def test_pattern_variation_grid_prompt_recolor_includes_target_color():
    prompt = get_pattern_variation_grid_prompt(
        "lace mesh DNA",
        recolor_fabric=True,
        fabric_color="#AABBCC",
    )
    assert "FABRIC RECOLOR" in prompt
    assert "#AABBCC" in prompt
