"""Tests for garment CAD prompt helpers."""

from ai_fashion_house.agents.garment_cad_agent.prompts import (
    DEFAULT_NEGATIVE_PROMPT,
    format_cad_prompt_summary,
    get_garment_cad_iteration_prompt,
    get_garment_cad_prompt,
    parse_cad_prompt_response,
)


def test_get_garment_cad_prompt_includes_requirement():
    prompt = get_garment_cad_prompt("针织罗纹领口平面技术图")
    assert "针织罗纹领口平面技术图" in prompt
    assert "English Prompt" in prompt
    assert "Negative Prompt" in prompt
    assert "2D Flat Projection" in prompt


def test_get_garment_cad_iteration_prompt_includes_feedback():
    prompt = get_garment_cad_iteration_prompt(
        "CAD design of rib collar, technical grid",
        "去掉右上角翻页样式",
    )
    assert "CAD design of rib collar, technical grid" in prompt
    assert "去掉右上角翻页样式" in prompt
    assert "without page curl" in prompt


def test_parse_cad_prompt_response_markdown_format():
    text = (
        "**English Prompt**: flat CAD rib collar sketch, engineering grid background\n\n"
        "**Negative Prompt**: 3D shadow, realistic rendering"
    )
    positive, negative = parse_cad_prompt_response(text)
    assert "rib collar" in positive
    assert "3D shadow" in negative


def test_parse_cad_prompt_response_fallback():
    positive, negative = parse_cad_prompt_response("flat technical sketch only")
    assert positive == "flat technical sketch only"
    assert negative == DEFAULT_NEGATIVE_PROMPT


def test_format_cad_prompt_summary():
    summary = format_cad_prompt_summary(
        user_requirement="罗纹领口",
        compiled_prompt="flat rib collar CAD",
        negative_prompt="3D shadow",
        is_iteration=True,
    )
    assert "罗纹领口" in summary
    assert "flat rib collar CAD" in summary
    assert "迭代修改" in summary
