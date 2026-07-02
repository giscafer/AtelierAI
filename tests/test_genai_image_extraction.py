from ai_fashion_house.utils.genai_client import (
    _extract_gemini_image_bytes,
    _normalize_image_mime_type,
    _summarize_gemini_image_response,
)


class _Inline:
    def __init__(self, data: bytes, mime_type: str = "image/png"):
        self.data = data
        self.mime_type = mime_type


class _Part:
    def __init__(self, *, inline_data=None, text=None):
        self.inline_data = inline_data
        self.text = text


class _Content:
    def __init__(self, parts):
        self.parts = parts


class _Candidate:
    def __init__(self, parts, finish_reason=None):
        self.content = _Content(parts)
        self.finish_reason = finish_reason


class _Response:
    def __init__(self, candidates, prompt_feedback=None):
        self.candidates = candidates
        self.prompt_feedback = prompt_feedback


def test_normalize_image_mime_type_maps_jpg():
    assert _normalize_image_mime_type("image/jpg") == "image/jpeg"


def test_extract_gemini_image_bytes_from_second_candidate():
    payload = b"png-bytes"
    response = _Response(
        [
            _Candidate([_Part(text="working on it")]),
            _Candidate([_Part(inline_data=_Inline(payload))]),
        ]
    )
    image_bytes, mime_type = _extract_gemini_image_bytes(response)
    assert image_bytes == payload
    assert mime_type == "image/png"


def test_summarize_gemini_image_response_includes_text_and_finish_reason():
    response = _Response(
        [_Candidate([_Part(text="cannot edit this photo")], finish_reason="IMAGE_OTHER")],
    )
    summary = _summarize_gemini_image_response(response)
    assert "IMAGE_OTHER" in summary
    assert "cannot edit this photo" in summary
