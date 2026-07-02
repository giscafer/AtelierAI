from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from ai_fashion_house.agents.fabric_weaver_agent.tools import (
    _build_idm_garment_description,
    _infer_idm_vton_category,
    _model_image_needs_crop,
    generate_try_on_idm_vton,
)
from ai_fashion_house.utils.replicate_client import (
    DEFAULT_IDM_VTON_MODEL,
    get_idm_vton_model_id,
    run_idm_vton,
)


def test_infer_idm_vton_category_dress():
    category, force_dc = _infer_idm_vton_category("one-piece midi lace dress", "")
    assert category == "dresses"
    assert force_dc is True


def test_infer_idm_vton_category_upper_body_default():
    category, force_dc = _infer_idm_vton_category("blouse styling", "")
    assert category == "upper_body"
    assert force_dc is False


def test_build_idm_garment_description_prefers_constraints():
    desc = _build_idm_garment_description("ignored", "cute pink top")
    assert desc == "cute pink top"


def test_model_image_needs_crop_non_standard_ratio():
    buffer = BytesIO()
    Image.new("RGB", (1000, 1000)).save(buffer, format="PNG")
    assert _model_image_needs_crop(buffer.getvalue()) is True


def test_model_image_needs_crop_standard_ratio():
    buffer = BytesIO()
    Image.new("RGB", (768, 1024)).save(buffer, format="PNG")
    assert _model_image_needs_crop(buffer.getvalue()) is False


def test_get_idm_vton_model_id_default():
    with patch.dict("os.environ", {}, clear=True):
        assert get_idm_vton_model_id() == DEFAULT_IDM_VTON_MODEL


@patch("ai_fashion_house.utils.replicate_client._get_replicate_client")
def test_run_idm_vton_calls_replicate(mock_get_client, monkeypatch):
    monkeypatch.setenv("REPLICATE_API_TOKEN", "test-token")
    import ai_fashion_house.utils.replicate_client as replicate_client_mod

    replicate_client_mod._replicate_client = None

    mock_output = MagicMock()
    mock_output.read.return_value = b"fake-image"
    mock_output.content_type = "image/jpeg"
    mock_client = MagicMock()
    mock_client.run.return_value = mock_output
    mock_get_client.return_value = mock_client

    human = BytesIO(b"human")
    garment = BytesIO(b"garment")
    data, mime = run_idm_vton(
        human_image=human,
        garment_image=garment,
        garment_description="lace dress",
        category="dresses",
        force_dc=True,
    )

    assert data == b"fake-image"
    assert mime == "image/jpeg"
    mock_client.run.assert_called_once()
    assert mock_client.run.call_args.kwargs["wait"] is False
    payload = mock_client.run.call_args.kwargs["input"]
    assert payload["human_img"] is human
    assert payload["garm_img"] is garment
    assert payload["garment_des"] == "lace dress"
    assert payload["category"] == "dresses"
    assert payload["force_dc"] is True


def test_run_idm_vton_requires_token(monkeypatch):
    monkeypatch.delenv("REPLICATE_API_TOKEN", raising=False)
    with pytest.raises(ValueError, match="换装服务尚未配置"):
        run_idm_vton(
            human_image=BytesIO(b"h"),
            garment_image=BytesIO(b"g"),
            garment_description="top",
        )


@patch("ai_fashion_house.agents.fabric_weaver_agent.tools.run_idm_vton")
@patch("ai_fashion_house.agents.fabric_weaver_agent.tools.upload_media_file_to_gcs")
def test_generate_try_on_idm_vton_persists_output(
    mock_upload,
    mock_run,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("MEDIA_FILES_BUCKET_GCS_URI", "gs://test-bucket")
    monkeypatch.setenv("OUTPUT_FOLDER", str(tmp_path))

    png_buffer = BytesIO()
    Image.new("RGB", (768, 1024)).save(png_buffer, format="PNG")
    png_bytes = png_buffer.getvalue()
    mock_run.return_value = (png_bytes, "image/png")

    result = generate_try_on_idm_vton(
        "session-1",
        category="dresses",
        garment_description="mermaid lace gown",
        model_image_bytes=png_bytes,
        garment_image_bytes=png_bytes,
    )

    assert result["filename"] == "try_on_image_1.png"
    assert len(result["bytes"]) > 0
    mock_run.assert_called_once()
    assert mock_run.call_args.kwargs["garment_description"] == "mermaid lace gown"
    mock_upload.assert_called_once()
