from ai_fashion_house.agents.fabric_weaver_agent.tools import (
    _condense_try_on_analysis,
    _extract_markdown_section,
    _infer_idm_vton_category,
    _build_idm_garment_description,
)
from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    get_model_scene_analysis_prompt,
    get_try_on_flat_garment_prompt,
)


def test_model_scene_analysis_prompt_includes_model_scene_spec():
    prompt = get_model_scene_analysis_prompt()
    assert "Model Scene Spec" in prompt
    assert "必须原样保留" in prompt
    assert "一体式" in prompt
    assert "garment_construction" in prompt
    assert "误判" in prompt


def test_model_scene_analysis_prompt_includes_discard_fields():
    prompt = get_model_scene_analysis_prompt()
    assert "原款面料花纹" in prompt
    assert "original_textile_to_discard" in prompt
    assert "structure_to_preserve" in prompt


def test_extract_markdown_section_returns_spec_body():
    text = "## Model Scene Spec\nKeep pose.\n\n## Other\nignore"
    assert _extract_markdown_section(text, "Model Scene Spec") == "Keep pose."


def test_condense_try_on_analysis_extracts_english_specs():
    model = "## Model Scene Spec\nSame pose and accessories.\n\n## 中文\n细节"
    fabric = "## Fabric Fidelity Spec\nExact lace scale.\n\n## 中文\n细节"
    model_spec, fabric_spec = _condense_try_on_analysis(model, fabric)
    assert model_spec == "Same pose and accessories."
    assert fabric_spec == "Exact lace scale."


def test_infer_idm_vton_category_from_chinese_dress():
    category, force_dc = _infer_idm_vton_category("一体式 婚纱 连衣裙", "")
    assert category == "dresses"
    assert force_dc is True


def test_build_idm_garment_description_from_spec():
    analysis = "## Model Scene Spec\n- `primary_garment_type`: midi lace dress\n"
    assert _build_idm_garment_description(analysis, "") == "midi lace dress"


def test_try_on_flat_garment_prompt_includes_recolor_block():
    prompt = get_try_on_flat_garment_prompt(
        "lace swatch analysis",
        "midi dress",
        recolor_fabric=True,
        fabric_color="#FF0000",
        fabric_pantone="18-1664",
    )
    assert "FABRIC RECOLOR" in prompt
    assert "#FF0000" in prompt
    assert "NO human model" in prompt
