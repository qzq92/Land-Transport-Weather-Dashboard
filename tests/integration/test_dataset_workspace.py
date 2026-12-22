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
PREVIEW_PATH = f"/api/v1/datasets/{DATASET_ID}/preview"


def test_search_loads_no_payloads_until_preview_is_selected() -> None:
    """Keep disabled assistance and keyword search separate from downloads."""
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
            SEARCH_PATH, json={"query": "school enrolment", "mode": "assisted"}
        )
        assert assisted.status_code == 200
        assert assisted.json()["status"] == "assistant_unavailable"
        assert client.get("/api/v1/datasets/invalid/preview").status_code == 422
        assert visited == []

        search = client.post(
            SEARCH_PATH, json={"query": "school enrolment", "mode": "keyword"}
        )
        assert search.status_code == 200
        assert search.json()["status"] == "ok"
        assert [row["dataset_id"] for row in search.json()["results"]] == [DATASET_ID]
        assert visited == [CATALOG_PATH]

        preview = client.get(PREVIEW_PATH)
        assert preview.status_code == 200
        assert preview.json()["rows"] == [{"enrolment": 120}]
        assert preview.json()["total_rows"] == 400
        assert preview.json()["truncated"] is True
        assert visited == [CATALOG_PATH, METADATA_PATH, ROWS_PATH]


@pytest.mark.parametrize(
    "endpoint",
    ["http://models.example/v1", "https://models.example/v1?token=value"],
)
def test_enabled_assistant_rejects_invalid_endpoints(endpoint: str) -> None:
    """Prevent enabling a hosted endpoint that cannot safely receive requests."""
    with pytest.raises(ValidationError, match="llm_base_url must be an HTTPS"):
        Settings(
            _env_file=None,
            assistant_enabled=True,
            llm_base_url=endpoint,
            llm_model="test-model",
            llm_api_key="test-key",
        )


def test_llm_settings_configure_the_openai_compatible_host() -> None:
    """Use the common LLM settings for OpenAI and compatible providers."""
    settings = Settings(
        _env_file=None,
        assistant_enabled=True,
        llm_base_url="https://api.openai.com/v1",
        llm_api_key="test-key",
        llm_model="test-model",
    )
    assert settings.llm_base_url == "https://api.openai.com/v1"
    assert settings.llm_model == "test-model"

    with pytest.raises(ValidationError, match="llm_model and llm_api_key"):
        Settings(
            _env_file=None,
            assistant_enabled=True,
            llm_base_url="https://models.example/v1",
            llm_model="test-model",
        )


def test_hosted_scope_decision_routes_only_dataset_queries() -> None:
    """Run the actual LangGraph graph and verify calls through the API boundary."""
    visited: list[str] = []

    def upstream(request: httpx.Request) -> httpx.Response:
        visited.append(request.url.path)
        if request.url.host == "models.example":
            payload = json.loads(request.content)
            assert [item["role"] for item in payload["messages"]] == ["system", "user"]
            query = payload["messages"][1]["content"]
            is_dataset = query == "Suggest a chart for school enrolment data"
            intent = {
                "scope": "dataset_search" if is_dataset else "out_of_scope",
                "query": "school enrolment" if is_dataset else None,
                "format": "csv" if is_dataset else None,
                "view": "line" if is_dataset else None,
            }
            return httpx.Response(
                200, json={"choices": [{"message": {"content": json.dumps(intent)}}]}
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
            llm_base_url="https://models.example/v1",
            llm_model="test-model",
            llm_api_key="test-key",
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
        assert visited == ["/v1/chat/completions"]

        supported = client.post(
            SEARCH_PATH,
            json={
                "query": "Suggest a chart for school enrolment data",
                "mode": "assisted",
            },
        )
        assert supported.status_code == 200
        assert supported.json()["view"] == "line"
        assert supported.json()["results"][0]["dataset_id"] == DATASET_ID
        assert visited == ["/v1/chat/completions", "/v1/chat/completions", CATALOG_PATH]
