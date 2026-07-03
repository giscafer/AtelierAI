import base64

from ai_fashion_house.agents.fabric_weaver_agent.workflow import (
    _build_try_on_design_brief,
    _try_on_reference_artifact,
)


def test_try_on_reference_artifact_encodes_image_bytes():
    artifact = _try_on_reference_artifact(
        filename="try_on_model_1.png",
        image_bytes=b"model-bytes",
        mime_type="image/png",
        section_name="模特图",
        section_key="try_on_model",
    )
    assert artifact["filename"] == "try_on_model_1.png"
    assert artifact["section_key"] == "try_on_model"
    assert base64.b64decode(artifact["content"]) == b"model-bytes"


def test_build_try_on_design_brief_garment_mode():
    brief = _build_try_on_design_brief(
        from_fabric=False,
        garment_description="短袖圆领 T 恤",
        extra_constraints="",
        category="upper_body",
    )
    assert "服装描述：短袖圆领 T 恤" in brief
    assert "类别：上装" in brief


def test_build_try_on_design_brief_fabric_mode_with_recolor():
    brief = _build_try_on_design_brief(
        from_fabric=True,
        garment_description="",
        extra_constraints="mermaid lace wedding dress",
        category="upper_body",
        recolor_fabric=True,
        fabric_color="#C4A77D",
        fabric_pantone="18-1234 TCX",
    )
    assert "成衣廓形：mermaid lace wedding dress" in brief
    assert "布料换色：18-1234 TCX" in brief
