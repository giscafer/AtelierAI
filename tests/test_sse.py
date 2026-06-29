"""SSE formatting unit tests."""

from ai_fashion_house.web.sse import format_sse_event


def test_format_sse_event():
    frame = format_sse_event("log", {"message": "hello"})
    assert frame.startswith("event: log\n")
    assert 'data: {"message": "hello"}' in frame
    assert frame.endswith("\n\n")
