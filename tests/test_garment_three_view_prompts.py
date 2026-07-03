from ai_fashion_house.agents.garment_three_view_agent.prompts import get_three_view_sheet_prompt


def test_three_view_prompt_includes_user_requirement():
    prompt = get_three_view_sheet_prompt("强调 V 领与长袖细节")
    assert "用户额外要求" in prompt
    assert "强调 V 领与长袖细节" in prompt


def test_three_view_prompt_omits_empty_user_requirement():
    prompt = get_three_view_sheet_prompt("   ")
    assert "用户额外要求" not in prompt
