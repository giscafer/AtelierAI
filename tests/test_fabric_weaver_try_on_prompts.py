from ai_fashion_house.agents.fabric_weaver_agent.prompts import (
    get_fabric_analysis_prompt_for_try_on,
    get_model_scene_analysis_prompt,
    get_try_on_image_prompt,
)
from ai_fashion_house.agents.fabric_weaver_agent.tools import (
    _condense_try_on_analysis,
    _extract_markdown_section,
)


def test_model_scene_analysis_prompt_includes_model_scene_spec():
    prompt = get_model_scene_analysis_prompt()
    assert "Model Scene Spec" in prompt
    assert "必须原样保留" in prompt
    assert "一体式" in prompt
    assert "garment_construction" in prompt
    assert "误判" in prompt


def test_fabric_analysis_prompt_for_try_on_focuses_on_motif_fidelity():
    prompt = get_fabric_analysis_prompt_for_try_on()
    assert "Fabric Fidelity Spec" in prompt
    assert "motif_identity" in prompt
    assert "人体对比图" not in prompt
    assert "forbidden_substitution" in prompt


def test_try_on_image_prompt_prioritizes_textile_fidelity():
    prompt = get_try_on_image_prompt(
        "model spec",
        "fabric spec",
        extra_constraints="keep midi silhouette",
    )
    assert "TEXTILE FIDELITY" in prompt
    assert "Reference Image 2" in prompt
    assert "keep midi silhouette" in prompt
    assert "retouching" not in prompt.lower()
    assert "Virtual try-on" not in prompt


def test_try_on_safety_minimal_prompt_is_short():
    prompt = get_try_on_image_prompt("model spec", "fabric spec", mode="safety_minimal")
    assert "Fashion composite" in prompt
    assert "TEXTILE FIDELITY" not in prompt
    assert len(prompt) < 800


def test_try_on_image_prompt_includes_garment_scope():
    prompt = get_try_on_image_prompt("model spec", "fabric spec")
    assert "one-piece dress" in prompt.lower()
    assert "lower body" in prompt.lower()


def test_extract_markdown_section_returns_spec_body():
    text = "## Model Scene Spec\nKeep pose.\n\n## Other\nignore"
    assert _extract_markdown_section(text, "Model Scene Spec") == "Keep pose."


def test_condense_try_on_analysis_extracts_english_specs():
    model = "## Model Scene Spec\nSame pose and accessories.\n\n## 中文\n细节"
    fabric = "## Fabric Fidelity Spec\nExact lace scale.\n\n## 中文\n细节"
    model_spec, fabric_spec = _condense_try_on_analysis(model, fabric)
    assert model_spec == "Same pose and accessories."
    assert fabric_spec == "Exact lace scale."
