from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    get_fabric_dna_prompt,
    get_pattern_variation_image_prompt,
    get_pattern_variation_plan_prompt,
    parse_pattern_variation_plan,
)
from ai_fashion_house.agents.fabric_weaver_agent.tools import pattern_variation_output_count


def test_fabric_dna_prompt_requires_transferable_dna():
    prompt = get_fabric_dna_prompt()
    assert "Fabric DNA" in prompt
    assert "不应复制" in prompt
    assert "style_language" in prompt


def test_pattern_variation_image_prompt_requires_new_motif():
    prompt = get_pattern_variation_image_prompt(
        "lace mesh DNA",
        "保持蕾丝风格，重新设计玫瑰细节",
    )
    assert "保持蕾丝风格，重新设计玫瑰细节" in prompt
    assert "flat textile pattern swatch" in prompt.lower()


def test_pattern_variation_image_prompt_recolor_only():
    prompt = get_pattern_variation_image_prompt(
        "lace mesh DNA",
        recolor_fabric=True,
        fabric_color="#AABBCC",
    )
    assert "FABRIC RECOLOR" in prompt
    assert "#AABBCC" in prompt
    assert "Recolor the textile" in prompt


def test_pattern_variation_plan_prompt_includes_direction():
    prompt = get_pattern_variation_plan_prompt(
        "lace DNA",
        "保持同款风格，只换花朵",
        variant_count=2,
    )
    assert "保持同款风格，只换花朵" in prompt
    assert "### Variation 1" in prompt
    assert "### Variation 2" in prompt


def test_parse_pattern_variation_plan_extracts_variants():
    plan_text = """
### Variation 1
Rose petals with five rounded lobes.
### Variation 2
Peony clusters with layered petals.
"""
    parsed = parse_pattern_variation_plan(
        plan_text,
        variant_count=2,
        design_direction="floral rework",
    )
    assert "Rose petals" in parsed[0]
    assert "Peony clusters" in parsed[1]


def test_pattern_variation_output_count():
    assert pattern_variation_output_count(recolor_fabric=True) == 1
    assert pattern_variation_output_count(recolor_fabric=False) == 2
