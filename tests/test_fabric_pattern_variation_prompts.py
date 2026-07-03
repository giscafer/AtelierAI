from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    assemble_pattern_design_direction,
    get_fabric_dna_prompt,
    get_pattern_edit_spec_compile_prompt,
    get_pattern_variation_image_prompt,
    get_pattern_variation_plan_prompt,
    parse_pattern_variation_plan,
    should_attach_pattern_reference,
)
from ai_fashion_house.agents.fabric_weaver_agent.tools import (
    format_pattern_variation_reference_label,
    pattern_variation_output_count,
)

SAMPLE_EDIT_SPEC = """
### Observed from reference
- textile_color: white lace on black ground
- ground_structure: dense hexagonal net
- main_motif_identity: peony-like blooms
- skeleton_elements: vines, leaves, small fillers

### Layer 1 — LOCK (do not change)
- Hex mesh density and transparency

### Layer 2 — REPLACE (must change visibly)
- All large main flowers become realistic roses with spiral petals

### Layer 3 — PRESERVE (keep from reference layout)
- Vines, leaves, small filler motifs

### Prohibitions
- Do not alter ground weave; no cartoon roses
"""


def test_assemble_pattern_design_direction_layers():
    assembled = assemble_pattern_design_direction(
        layer_lock="保持网底疏密",
        layer_replace="改为玫瑰",
        layer_preserve="保留藤蔓",
        layer_prohibitions="不要简笔画",
    )
    assert "底层锁定：保持网底疏密" in assembled
    assert "主花替换：改为玫瑰" in assembled
    assert "骨架保留：保留藤蔓" in assembled
    assert "禁止：不要简笔画" in assembled


def test_assemble_pattern_design_direction_skips_empty_layers():
    assembled = assemble_pattern_design_direction(
        layer_replace="改为玫瑰",
    )
    assert assembled == "主花替换：改为玫瑰"
    assert "底层锁定" not in assembled


def test_fabric_dna_prompt_requires_transferable_dna():
    prompt = get_fabric_dna_prompt()
    assert "Fabric DNA" in prompt
    assert "选择性花型编辑" in prompt
    assert "style_language" in prompt


def test_fabric_dna_prompt_includes_design_direction():
    prompt = get_fabric_dna_prompt("保持蕾丝风格，重新设计玫瑰细节")
    assert "保持蕾丝风格，重新设计玫瑰细节" in prompt
    assert "must_preserve" in prompt
    assert "must_redesign" in prompt
    assert "reference_motif_identity" in prompt
    assert "target_motif_identity" in prompt


def test_pattern_edit_spec_compile_prompt_uses_reference_color_truth():
    prompt = get_pattern_edit_spec_compile_prompt(
        "主花替换为写实多层白玫瑰，螺旋向心花瓣",
        "lace DNA",
    )
    assert "Color truth from reference" in prompt
    assert "主花替换为写实多层白玫瑰，螺旋向心花瓣" in prompt
    assert "Partial input is normal" in prompt
    assert "auto-infer" in prompt.lower()
    assert "Layer 1 — LOCK" in prompt
    assert "Layer 2 — REPLACE" in prompt
    assert "Layer 3 — PRESERVE" in prompt


def test_pattern_variation_image_prompt_surgical_edit_mode():
    direction = "保持同款蕾丝风格，把花型换成玫瑰花，要逼真"
    prompt = get_pattern_variation_image_prompt(
        "lace mesh DNA",
        direction,
        edit_spec=SAMPLE_EDIT_SPEC,
        attach_reference=True,
    )
    assert "PATTERN SURGICAL EDIT" in prompt
    assert "Layer 2 — REPLACE" in prompt
    assert direction in prompt
    assert "edit source" in prompt.lower()
    assert "NO REFERENCE IMAGE ATTACHED" not in prompt


def test_should_attach_pattern_reference_always_true():
    assert should_attach_pattern_reference(recolor_fabric=True, design_direction="") is True
    assert should_attach_pattern_reference(
        recolor_fabric=True,
        design_direction="换成玫瑰花",
    ) is True
    assert should_attach_pattern_reference(
        recolor_fabric=False,
        design_direction="换成玫瑰花",
    ) is True


def test_pattern_variation_image_prompt_recolor_only():
    prompt = get_pattern_variation_image_prompt(
        "lace mesh DNA",
        recolor_fabric=True,
        fabric_color="#AABBCC",
    )
    assert "FABRIC RECOLOR" in prompt
    assert "#AABBCC" in prompt
    assert "Recolor the textile" in prompt.lower() or "recolor" in prompt.lower()


def test_pattern_variation_plan_prompt_includes_edit_spec():
    prompt = get_pattern_variation_plan_prompt(
        "lace DNA",
        "保持同款风格，只换花朵",
        variant_count=2,
        edit_spec=SAMPLE_EDIT_SPEC,
    )
    assert "保持同款风格，只换花朵" in prompt
    assert "Layer 2 REPLACE" in prompt
    assert "### Variation 1" in prompt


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
    assert pattern_variation_output_count(recolor_fabric=False) == 1


def test_reference_label_surgical_edit_mode():
    label = format_pattern_variation_reference_label(surgical_edit=True)
    assert "SURGICAL EDIT SOURCE" in label
    assert "Layer 1 LOCK" in label
    assert "Layer 2 REPLACE" in label


def test_reference_label_includes_design_direction():
    label = format_pattern_variation_reference_label("只改花朵细节")
    assert "只改花朵细节" in label
    assert "MUST implement" in label
