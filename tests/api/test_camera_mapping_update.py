"""Tests for refreshing the LTA traffic-camera ID mapping."""

import importlib.util
import json
import sys
from http.client import HTTPMessage
from io import BytesIO
from pathlib import Path
from types import ModuleType, SimpleNamespace
from urllib.request import Request

import pytest

UPDATE_SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "features"
    / "land_transport"
    / "road"
    / "update_camera_mapping.py"
)
UPDATE_SCRIPT_SPEC = importlib.util.spec_from_file_location(
    "camera_mapping_update",
    UPDATE_SCRIPT,
)
if UPDATE_SCRIPT_SPEC is None or UPDATE_SCRIPT_SPEC.loader is None:
    raise RuntimeError("Could not load the camera mapping refresh script")
update_camera_mapping = importlib.util.module_from_spec(UPDATE_SCRIPT_SPEC)
sys.modules[UPDATE_SCRIPT_SPEC.name] = update_camera_mapping
UPDATE_SCRIPT_SPEC.loader.exec_module(update_camera_mapping)

ANNEX_PAGE = """\
ANNEX G
LOCATION DESCRIPTION OF CAMERA ID FOR 2.17 TRAFFIC IMAGES
Camera ID
Location Description
2701
Woodlands Causeway (Towards Johor)
2702 Woodlands Checkpoint
2704 BKE (Woodlands Checkpoint) - Woodlands F/O
82
"""


def fake_pypdf_module(reader: SimpleNamespace) -> ModuleType:
    """Provide a minimal PDF reader module without a real PDF fixture."""
    module = ModuleType("pypdf")
    module.PdfReader = lambda _data: reader
    return module


def test_default_output_targets_repository_data_directory() -> None:
    expected_output = (
        Path(__file__).resolve().parents[2] / "data" / "lta_camera_id_mapping.json"
    )

    assert update_camera_mapping.DEFAULT_OUTPUT == expected_output


def test_download_guide_uses_curl_after_python_tls_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(update_camera_mapping, "CURL_FIRST", False)

    def fail_with_tls_error(*_args: object, **_kwargs: object) -> object:
        raise OSError("TLS error")

    monkeypatch.setattr(
        update_camera_mapping,
        "_download_with_urllib",
        fail_with_tls_error,
    )

    def run_curl(args: list[str], **_kwargs: object) -> SimpleNamespace:
        assert args[args.index("--proto") + 1] == "=https"
        assert args[args.index("--proto-redir") + 1] == "=https"
        return SimpleNamespace(stdout=b"%PDF-test")

    monkeypatch.setattr(update_camera_mapping.subprocess, "run", run_curl)
    assert update_camera_mapping.download_guide() == b"%PDF-test"


def test_download_guide_rejects_non_https_urls() -> None:
    """Reject non-HTTPS URLs before contacting a provider."""
    with pytest.raises(ValueError, match="must use HTTPS"):
        update_camera_mapping.download_guide("file:///guide.pdf")


def test_guide_redirects_must_also_use_https() -> None:
    """Allow HTTPS redirects but reject requests to non-HTTPS destinations."""
    handler = update_camera_mapping._HttpsRedirectHandler()
    request = Request(update_camera_mapping.GUIDE_URL)
    target = "https://example.test/guide.pdf"
    redirected = handler.redirect_request(
        request, BytesIO(), 302, "Found", HTTPMessage(), target,
    )
    assert redirected is not None
    assert redirected.full_url == target

    with pytest.raises(ValueError, match="must use HTTPS"):
        handler.redirect_request(
            request, BytesIO(), 302, "Found", HTTPMessage(),
            "http://example.test/guide.pdf",
        )


def test_parse_camera_mapping_extracts_annex_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = SimpleNamespace(extract_text=lambda: ANNEX_PAGE)
    reader = SimpleNamespace(pages=[page])
    monkeypatch.setitem(sys.modules, "pypdf", fake_pypdf_module(reader))

    mapping = update_camera_mapping.parse_camera_mapping(b"pdf-bytes")

    assert mapping == {
        "2701": "Woodlands Causeway (Towards Johor)",
        "2702": "Woodlands Checkpoint",
        "2704": "BKE (Woodlands Checkpoint) - Woodlands F/O",
    }


def test_parse_camera_mapping_rejects_missing_annex(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = SimpleNamespace(extract_text=lambda: "Guide contents without Annex G")
    reader = SimpleNamespace(pages=[page])
    monkeypatch.setitem(sys.modules, "pypdf", fake_pypdf_module(reader))

    with pytest.raises(ValueError, match="expected Annex G"):
        update_camera_mapping.parse_camera_mapping(b"pdf-bytes")


def test_write_mapping_replaces_json_atomically(tmp_path: Path) -> None:
    output = tmp_path / "nested" / "camera_mapping.json"
    update_camera_mapping.write_mapping(
        {"2701": "Woodlands Causeway"},
        output,
    )

    assert json.loads(output.read_text(encoding="utf-8")) == {
        "2701": "Woodlands Causeway"
    }
    assert b"\r\n" not in output.read_bytes()


def test_write_mapping_rejects_empty_mapping(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty camera mapping"):
        update_camera_mapping.write_mapping({}, tmp_path / "mapping.json")
