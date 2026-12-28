"""Verify dataset lookup and preview through the application's public routes."""

import json

import httpx
import pytest
from backend.conf.settings import Settings
from backend.main import create_app
from fastapi.testclient import TestClient
from pydantic import ValidationError

DATASET_ID = "d_11e68bba3b3c76733475a72d09759eeb"
DATASET_NAME = "School Enrolment by Year"
CATALOG_PATH = "/v2/public/api/datasets"
METADATA_PATH = f"{CATALOG_PATH}/{DATASET_ID}/metadata"
ROWS_PATH = "/api/action/datastore_search"
SEARCH_PATH = "/api/v1/datasets/search"
ASSISTANT_STATUS_PATH = "/api/v1/datasets/assistant/status"
PREVIEW_PATH = f"/api/v1/datasets/{DATASET_ID}/preview"
OPENAI_KEY = "test-openai-key"


def _decision_answer(name: str, choice: str) -> dict[str, object]:
    return {
        "type": "choice",
        "name": name,
        "choice": choice,
        "confidence": 1.0,
        "probabilities": [{"value": choice, "probability": 1.0}],
    }


@pytest.mark.parametrize("enabled", [False, True])
def test_assistant_status_reports_configuration_without_upstream_calls(
    enabled: bool,
) -> None:
    """Expose only the configured flag, even when an API key is present.

    Args:
        enabled: The app's configured assistant state.

    Returns:
        None.

    Examples:
        >>> test_assistant_status_reports_configuration_without_upstream_calls(False)
    """

    def upstream(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Status made an unexpected upstream request: {request.url.host}")

    app = create_app(
        Settings(
            _env_file=None,
            assistant_enabled=enabled,
            openai_api_key=OPENAI_KEY,
            redis_url=None,
        ),
        http_transport=httpx.MockTransport(upstream),
        refresh_speed_cameras_on_startup=False,
    )
    with TestClient(app) as client:
        status = client.get(ASSISTANT_STATUS_PATH)

    assert status.status_code == 200
    assert status.json() == {"enabled": enabled}
    assert status.headers["Cache-Control"] == "no-store"


def test_search_loads_no_payloads_until_preview_is_selected() -> None:
    """Fall back to keyword metadata without loading any rows before selection."""
    catalog_dataset = {
        "datasetId": DATASET_ID,
        "name": DATASET_NAME,
        "format": "CSV",
        "status": "active",
    }
    visited: list[str] = []

    def upstream(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        visited.append(path)
        if path == CATALOG_PATH:
            pages = {"datasets": [catalog_dataset], "pages": 1}
            return httpx.Response(200, json={"code": 1, "data": pages})
        if path == METADATA_PATH:
            return httpx.Response(200, json={"code": 1, "data": catalog_dataset})
        if path == ROWS_PATH:
            assert request.url.params["resource_id"] == DATASET_ID
            assert 0 < int(request.url.params["limit"]) <= 200
            sample = {
                "fields": [{"id": "enrolment", "type": "numeric"}],
                "records": [{"enrolment": 120}],
                "total": 400,
            }
            return httpx.Response(200, json={"success": True, "result": sample})
        pytest.fail(f"Unexpected upstream path: {path}")

    app = create_app(
        Settings(_env_file=None, assistant_enabled=False, redis_url=None),
        http_transport=httpx.MockTransport(upstream),
        refresh_speed_cameras_on_startup=False,
    )
    with TestClient(app) as client:
        assert visited == []
        assisted = client.post(
            SEARCH_PATH,
            json={"query": "Show school enrolment as a line chart", "mode": "assisted"},
        )
        assert assisted.status_code == 200
        assert assisted.json()["status"] == "ok"
        assert assisted.json()["view"] is None
        assert "Showing Data.gov.sg keyword results" in assisted.json()["message"]
        assert [row["dataset_id"] for row in assisted.json()["results"]] == [DATASET_ID]
        assert client.get("/api/v1/datasets/invalid/preview").status_code == 422
        assert visited == [CATALOG_PATH]

        search = client.post(
            SEARCH_PATH, json={"query": "school enrolment", "mode": "keyword"}
        )
        assert search.status_code == 200
        assert search.json()["status"] == "ok"
        assert [row["dataset_id"] for row in search.json()["results"]] == [DATASET_ID]
        assert visited == [CATALOG_PATH, CATALOG_PATH]

        preview = client.get(PREVIEW_PATH)
        assert preview.status_code == 200
        assert preview.json()["rows"] == [{"enrolment": 120}]
        assert preview.json()["total_rows"] == 400
        assert preview.json()["truncated"] is True
        assert visited == [CATALOG_PATH, CATALOG_PATH, METADATA_PATH, ROWS_PATH]


def test_enabled_assistant_requires_openai_credentials() -> None:
    """Require the OpenAI key when hosted classification is enabled."""
    with pytest.raises(ValidationError, match="decision_model and openai_api_key"):
        Settings(_env_file=None, assistant_enabled=True)


def test_decisions_settings_read_backend_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Load hosted model configuration from the documented environment names."""
    monkeypatch.setenv("BACKEND_ASSISTANT_ENABLED", "true")
    monkeypatch.setenv("BACKEND_OPENAI_API_KEY", OPENAI_KEY)
    monkeypatch.setenv("BACKEND_DECISION_MODEL", "gpt-6-luna")

    settings = Settings(_env_file=None)

    assert settings.assistant_enabled is True
    assert settings.decision_model == "gpt-6-luna"
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == OPENAI_KEY


def test_hosted_scope_decision_routes_only_dataset_queries() -> None:
    """Apply a view hint to genuine catalog metadata without fetching any rows."""
    visited: list[str] = []

    def upstream(request: httpx.Request) -> httpx.Response:
        visited.append(f"{request.url.host}{request.url.path}")
        if request.url.host == "api.openai.com":
            payload = json.loads(request.content)
            query = payload["input"]
            is_dataset = query == "Suggest a chart for school enrolment data"
            answers = [
                _decision_answer(
                    "scope", "dataset_search" if is_dataset else "out_of_scope"
                ),
                _decision_answer(
                    "view", "line" if is_dataset else "not_requested"
                ),
            ]
            return httpx.Response(
                200, json={"model": "gpt-6-luna", "answers": answers, "usage": {}}
            )
        if request.url.path == CATALOG_PATH:
            pages = {
                "datasets": [
                    {"datasetId": DATASET_ID, "format": "CSV", "name": DATASET_NAME}
                ],
                "pages": 1,
            }
            return httpx.Response(200, json={"code": 1, "data": pages})
        pytest.fail(f"Unexpected upstream path: {request.url.path}")

    app = create_app(
        Settings(
            _env_file=None,
            assistant_enabled=True,
            openai_api_key=OPENAI_KEY,
            rate_limit_per_minute=600,
        ),
        http_transport=httpx.MockTransport(upstream),
        refresh_speed_cameras_on_startup=False,
    )
    with TestClient(app) as client:
        unrelated = client.post(
            SEARCH_PATH,
            json={"query": "What is the capital of France?", "mode": "assisted"},
        )
        assert unrelated.status_code == 200
        assert unrelated.json()["message"] == "I am unable to proceed with your request"
        assert visited == ["api.openai.com/v1/decisions"]

        supported = client.post(
            SEARCH_PATH,
            json={
                "query": "Suggest a chart for school enrolment data",
                "mode": "assisted",
            },
        )
        assert supported.status_code == 200
        assert supported.json()["status"] == "ok"
        assert supported.json()["view"] == "line"
        (dataset,) = supported.json()["results"]
        assert dataset["dataset_id"] == DATASET_ID
        assert dataset["title"] == DATASET_NAME
        assert dataset["source_url"] == f"https://data.gov.sg/datasets/{DATASET_ID}/view"
        assert visited == [
            "api.openai.com/v1/decisions",
            "api.openai.com/v1/decisions",
            f"api-production.data.gov.sg{CATALOG_PATH}",
        ]
