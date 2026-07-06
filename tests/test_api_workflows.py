"""API health and workflow route tests (no Vertex/GCS calls)."""

import pytest
from fastapi.testclient import TestClient

from ai_fashion_house.web.api import api

client = TestClient(api)


@pytest.fixture(autouse=True)
def disable_credits(monkeypatch):
    monkeypatch.setenv("CREDITS_ENABLED", "0")
    import ai_fashion_house.db.store as store_mod

    store_mod._store = None


def test_health_check():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["message"] == "Atelier AI API is running!"


def test_media_models_catalog():
    response = client.get("/media-models")
    assert response.status_code == 200
    body = response.json()
    assert body["default_image_model"] == "flux-2-pro"
    assert body["default_video_model"] == "seedance-2-fast"
    assert any(m["key"] == "flux-2-pro" for m in body["image_models"])
    assert any(m["key"] == "seedance-2-fast" for m in body["video_models"])


def test_start_design_rejects_unknown_image_model():
    response = client.post(
        "/workflows/start-design",
        json={"prompt": "test silk evening gown", "image_model": "not-a-model"},
    )
    assert response.status_code == 422


def test_start_design_requires_prompt():
    response = client.post("/workflows/start-design", json={})
    assert response.status_code == 422


def test_start_design_accepts_job():
    response = client.post("/workflows/start-design", json={"prompt": "test silk evening gown"})
    assert response.status_code == 202
    body = response.json()
    assert body["workflow"] == "start_design"
    assert body["job_id"]
    assert body["stream_url"].endswith("/events")


def test_start_design_rejects_prompt_over_max_length():
    response = client.post(
        "/workflows/start-design",
        json={"prompt": "x" * 1001},
    )
    assert response.status_code == 422


def test_fabric_weaver_images_requires_images_field():
    response = client.post("/workflows/fabric-weaver/images", json={})
    assert response.status_code == 422


def test_fabric_weaver_images_rejects_invalid_display_scene():
    response = client.post(
        "/workflows/fabric-weaver/images",
        json={
            "images": [{"data": "aGVsbG8=", "mime_type": "image/png"}],
            "display_scene": "beach",
        },
    )
    assert response.status_code == 422


def test_fabric_weaver_images_rejects_invalid_fabric_color():
    response = client.post(
        "/workflows/fabric-weaver/images",
        json={
            "images": [{"data": "aGVsbG8=", "mime_type": "image/png"}],
            "recolor_fabric": True,
            "fabric_color": "not-a-color",
        },
    )
    assert response.status_code == 422


def test_fabric_weaver_pattern_variations_requires_images_field():
    response = client.post("/workflows/fabric-weaver/pattern-variations", json={})
    assert response.status_code == 422


def test_fabric_weaver_pattern_variations_requires_design_direction_without_recolor():
    response = client.post(
        "/workflows/fabric-weaver/pattern-variations",
        json={
            "images": [{"data": "aGVsbG8=", "mime_type": "image/png"}],
        },
    )
    assert response.status_code == 422


def test_fabric_weaver_pattern_variations_rejects_invalid_fabric_color():
    response = client.post(
        "/workflows/fabric-weaver/pattern-variations",
        json={
            "images": [{"data": "aGVsbG8=", "mime_type": "image/png"}],
            "recolor_fabric": True,
            "fabric_color": "not-a-color",
        },
    )
    assert response.status_code == 422


def test_fabric_weaver_garment_cad_requires_user_requirement():
    response = client.post("/workflows/fabric-weaver/garment-cad", json={})
    assert response.status_code == 422


def test_fabric_weaver_garment_cad_iteration_requires_current_prompt():
    response = client.post(
        "/workflows/fabric-weaver/garment-cad",
        json={
            "user_requirement": "罗纹领口平面技术图",
            "feedback": "去掉翻页",
        },
    )
    assert response.status_code == 422


def test_fabric_weaver_garment_cad_accepts_job(monkeypatch):
    async def fake_run(_job, _data):
        return None

    monkeypatch.setattr(
        "ai_fashion_house.web.api.run_fabric_weaver_garment_cad",
        fake_run,
    )
    response = client.post(
        "/workflows/fabric-weaver/garment-cad",
        json={
            "user_requirement": "罗纹领口平面技术图，带网格背景",
        },
    )
    assert response.status_code == 202
    body = response.json()
    assert body["workflow"] == "fabric_weaver"
    assert body["phase"] == "garment_cad"


def test_fabric_weaver_pattern_variations_accepts_design_layers(monkeypatch):
    async def fake_run(_job, _data):
        return None

    monkeypatch.setattr(
        "ai_fashion_house.web.api.run_fabric_weaver_pattern_variations",
        fake_run,
    )
    response = client.post(
        "/workflows/fabric-weaver/pattern-variations",
        json={
            "images": [{"data": "aGVsbG8=", "mime_type": "image/png"}],
            "design_layers": {
                "lock": "保持网底",
                "replace": "改为玫瑰",
                "preserve": "",
                "prohibitions": "",
            },
        },
    )
    assert response.status_code == 202


def test_fabric_weaver_pattern_variations_accepts_job(monkeypatch):
    async def fake_run(_job, _data):
        return None

    monkeypatch.setattr(
        "ai_fashion_house.web.api.run_fabric_weaver_pattern_variations",
        fake_run,
    )
    response = client.post(
        "/workflows/fabric-weaver/pattern-variations",
        json={
            "images": [{"data": "aGVsbG8=", "mime_type": "image/png"}],
            "design_direction": "保持蕾丝风格，重新设计花朵",
        },
    )
    assert response.status_code == 202
    body = response.json()
    assert body["workflow"] == "fabric_weaver"
    assert body["phase"] == "pattern_variations"
    assert body["job_id"]
    assert body["stream_url"].endswith("/events")


def test_fabric_weaver_try_on_requires_images():
    response = client.post("/workflows/fabric-weaver/try-on", json={})
    assert response.status_code == 422


def test_fabric_weaver_try_on_requires_fabric_image():
    response = client.post(
        "/workflows/fabric-weaver/try-on",
        json={
            "model_image": {"data": "aGVsbG8=", "mime_type": "image/png"},
        },
    )
    assert response.status_code == 422


def test_fabric_weaver_try_on_accepts_job(monkeypatch):
    async def fake_run(_job, _data):
        return None

    monkeypatch.setattr(
        "ai_fashion_house.web.api.run_fabric_weaver_try_on",
        fake_run,
    )
    response = client.post(
        "/workflows/fabric-weaver/try-on",
        json={
            "model_image": {"data": "aGVsbG8=", "mime_type": "image/png"},
            "fabric_image": {"data": "aGVsbG8=", "mime_type": "image/png"},
            "from_fabric": False,
            "garment_description": "short sleeve T-shirt",
            "category": "upper_body",
            "extra_constraints": "keep A-line midi dress",
        },
    )
    assert response.status_code == 202
    body = response.json()
    assert body["workflow"] == "fabric_weaver"
    assert body["phase"] == "try_on"
    assert body["job_id"]
    assert body["stream_url"].endswith("/events")


def test_garment_three_view_requires_images():
    response = client.post("/workflows/garment-three-view", json={})
    assert response.status_code == 422


def test_library_video_requires_item_id():
    response = client.post("/workflows/library/video", json={})
    assert response.status_code == 422


def test_job_events_not_found():
    response = client.get("/jobs/00000000-0000-0000-0000-000000000000/events")
    assert response.status_code == 404


def test_start_design_streams_when_accept_sse():
    with client.stream(
        "POST",
        "/workflows/start-design",
        json={"prompt": "test silk evening gown"},
        headers={"Accept": "text/event-stream"},
    ) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers.get("content-type", "")
        first_line = next(response.iter_lines())
        assert first_line.startswith("event: job_started")
