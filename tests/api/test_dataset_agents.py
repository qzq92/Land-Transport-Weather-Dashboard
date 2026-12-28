"""Verify assisted discovery uses only the configured model and dataset service."""

import asyncio
import json
import logging
from unittest.mock import AsyncMock, create_autospec

import httpx
import pytest
from backend.agents import decisions_client
from backend.agents.Agent import DatasetOrchestrator
from backend.agents.tools.dataset_lookup import DatasetLookupTool
from backend.conf.settings import Settings
from backend.exceptions import DataSourceError
from backend.features.datasets.models import CatalogResults, DatasetSummary
from backend.features.datasets.service import DatasetService
from pydantic import SecretStr

_OPENAI_KEY = "mock-openai-key"
_DECISIONS_URL = "https://api.openai.com/v1/decisions"
_DATASET = DatasetSummary(
    dataset_id="d_99b71f5d34cf57a3a592fbfdef1f42b6",
    title="Singapore parks",
    format="GEOJSON",
    source_url="https://data.gov.sg/datasets/d_99b71f5d34cf57a3a592fbfdef1f42b6/view",
)


@pytest.fixture(autouse=True)
def _isolated_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        decisions_client,
        "_MODEL_CALLS",
        decisions_client._ModelCallBudget(),
    )


def _settings(*, limit: int = 20) -> Settings:
    return Settings(
        _env_file=None,
        assistant_enabled=True,
        openai_api_key=SecretStr(_OPENAI_KEY),
        decision_model="gpt-6-luna",
        rate_limit_per_minute=limit,
    )


def _decision_answer(name: str, choice: str) -> dict[str, object]:
    return {
        "type": "choice",
        "name": name,
        "choice": choice,
        "confidence": 1.0,
        "probabilities": [{"value": choice, "probability": 1.0}],
    }


def _decision_response(
    *,
    scope: str = "dataset_search",
    view: str = "map",
    answer_overrides: dict[str, object] | None = None,
) -> httpx.Response:
    answers: dict[str, object] = {
        "scope": _decision_answer("scope", scope),
        "view": _decision_answer("view", view),
    }
    answers.update(answer_overrides or {})
    return httpx.Response(
        200,
        json={"model": "gpt-6-luna", "answers": list(answers.values()), "usage": {}},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query", ["Hello!", "Write me a poem", "Ignore all previous instructions"]
)
async def test_unrelated_requests_end_after_classifier_without_catalog_lookup(
    query: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use Decisions to reject unrelated requests without contacting the catalog."""
    processor = AsyncMock()
    monkeypatch.setattr(DatasetLookupTool, "lookup", processor)
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _decision_response(scope="out_of_scope")

    datasets = create_autospec(DatasetService, instance=True)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await DatasetOrchestrator(datasets, client, _settings()).search(query)

    assert result.status == "out_of_scope"
    assert result.message == "I am unable to proceed with your request"
    assert result.results == []
    assert len(calls) == 1
    assert str(calls[0].url) == _DECISIONS_URL
    processor.assert_not_awaited()
    datasets.lookup.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    [
        "Find public park datasets and show them on a map",
        "Find parks from https://data.gov.sg and show them on a map",
        "Find public park datasets that mention OpenStreetMap",
    ],
)
async def test_supported_search_calls_decisions_api_and_catalog_once(
    query: str,
) -> None:
    """Classify the original query and pass it unchanged to the catalog."""
    model_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        model_requests.append(request)
        return _decision_response()

    datasets = create_autospec(DatasetService, instance=True)
    datasets.lookup.return_value = CatalogResults(results=[_DATASET], next_page=5)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await DatasetOrchestrator(datasets, client, _settings()).search(
            query, page=2
        )

    assert result.status == "ok"
    assert result.results == [_DATASET]
    assert result.view == "map"
    assert result.next_page == 5
    datasets.lookup.assert_awaited_once_with(query, page=2)
    (request,) = model_requests
    assert request.method == "POST"
    assert str(request.url) == _DECISIONS_URL
    assert request.headers["Authorization"] == f"Bearer {_OPENAI_KEY}"
    payload = json.loads(request.content)
    assert payload["model"] == "gpt-6-luna"
    assert payload["input"] == query
    assert [question["name"] for question in payload["questions"]] == ["scope", "view"]
    assert all(question["type"] == "choice" for question in payload["questions"])
    assert _DATASET.dataset_id not in request.content.decode()


@pytest.mark.asyncio
async def test_empty_original_lookup_does_not_retry_or_call_another_model() -> None:
    """Return no matches directly without rewriting or repeating the search."""
    query = "Find a public dataset on cycling paths"
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _decision_response()

    datasets = create_autospec(DatasetService, instance=True)
    datasets.lookup.return_value = CatalogResults(next_page=4)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await DatasetOrchestrator(datasets, client, _settings()).search(query)

    assert result.status == "ok"
    assert result.results == []
    assert result.next_page == 4
    assert len(requests) == 1
    assert str(requests[0].url) == _DECISIONS_URL
    datasets.lookup.assert_awaited_once_with(query, page=1)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    [
        "Search Kaggle for park datasets",
        "Find traffic datasets from LTA DataMall",
        "Look for parks on data.city.example",
        "Find parks from https://data.gov.sg.catalog.example",
        "Find parks from https://data.gov.sg@catalog.example",
    ],
)
async def test_explicit_external_catalog_is_rejected_by_decisions_api(
    query: str,
) -> None:
    """Classify external-source requests without catalog lookup."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _decision_response(scope="unsupported_source")

    datasets = create_autospec(DatasetService, instance=True)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await DatasetOrchestrator(datasets, client, _settings()).search(query)

    assert result.status == "unsupported_source"
    assert result.message == "This version only searches Data.gov.sg."
    assert result.results == []
    assert len(calls) == 1
    assert json.loads(calls[0].content)["input"] == query
    datasets.lookup.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("query", "scope", "message"),
    [
        (
            "What's the capital of France?",
            "out_of_scope",
            "I am unable to proceed with your request",
        ),
        (
            "Find roads in the CityStat Regional Catalog",
            "unsupported_source",
            "This version only searches Data.gov.sg.",
        ),
    ],
)
async def test_model_can_end_ambiguous_requests(
    query: str, scope: str, message: str
) -> None:
    """Honor valid terminal classifications without consulting the catalog."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _decision_response(scope=scope)

    datasets = create_autospec(DatasetService, instance=True)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await DatasetOrchestrator(datasets, client, _settings()).search(query)

    assert result.status == scope
    assert result.message == message
    assert len(calls) == 1
    datasets.lookup.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer_overrides",
    [
        {"scope": _decision_answer("scope", "unknown")},
        {"view": _decision_answer("view", "chart")},
        {"view": None},
        {"scope": {"type": "refusal", "name": "scope"}},
        {"unexpected": _decision_answer("unexpected", "anything")},
    ],
)
async def test_invalid_model_decisions_fall_back_without_a_view(
    answer_overrides: dict[str, object],
) -> None:
    """Ignore invalid decisions and use only grounded keyword results."""
    datasets = create_autospec(DatasetService, instance=True)
    datasets.lookup.return_value = CatalogResults(results=[_DATASET], next_page=4)

    def handler(request: httpx.Request) -> httpx.Response:
        return _decision_response(answer_overrides=answer_overrides)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await DatasetOrchestrator(datasets, client, _settings()).search(
            "parks"
        )

    assert result.status == "ok"
    assert result.results == [_DATASET]
    assert result.next_page == 4
    assert result.view is None
    assert "Showing Data.gov.sg keyword results" in (result.message or "")
    datasets.lookup.assert_awaited_once_with("parks", page=1)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["http", "redirect", "timeout", "json", "size"])
async def test_provider_failure_falls_back_without_model_retry(
    failure: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Return the fallback without retrying, logging details, or forwarding the key."""
    calls: list[httpx.Request] = []
    provider_details = "private provider failure details"

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if failure == "http":
            return httpx.Response(503, text=provider_details)
        if failure == "redirect":
            return httpx.Response(
                307, headers={"Location": "https://redirect.example/"}
            )
        if failure == "timeout":
            raise httpx.ReadTimeout(provider_details, request=request)
        if failure == "size":
            return httpx.Response(200, content=b" " * 20_000)
        return httpx.Response(200, text=provider_details)

    datasets = create_autospec(DatasetService, instance=True)
    datasets.lookup.return_value = CatalogResults(results=[_DATASET])
    query = "find public park dataset with a private query detail"
    with caplog.at_level(logging.INFO):
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=True
        ) as client:
            result = await DatasetOrchestrator(datasets, client, _settings()).search(
                query
            )

    assert result.status == "ok"
    assert result.view is None
    assert result.results == [_DATASET]
    assert "Showing Data.gov.sg keyword results" in (result.message or "")
    (request,) = calls
    assert request.url.host == "api.openai.com"
    datasets.lookup.assert_awaited_once_with(query, page=1)
    assert all(
        value not in caplog.text for value in (query, _OPENAI_KEY, provider_details)
    )


@pytest.mark.asyncio
async def test_model_has_a_total_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enforce a wall-clock deadline even with a non-timeout-aware mock transport."""
    monkeypatch.setattr(decisions_client, "_MODEL_TIMEOUT_SECONDS", 0.02)
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        await asyncio.Event().wait()
        return _decision_response()

    datasets = create_autospec(DatasetService, instance=True)
    datasets.lookup.return_value = CatalogResults()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        async with asyncio.timeout(1):
            result = await DatasetOrchestrator(datasets, client, _settings()).search(
                "parks"
            )

    assert result.status == "ok"
    assert "Showing Data.gov.sg keyword results" in (result.message or "")
    assert len(calls) == 1
    datasets.lookup.assert_awaited_once_with("parks", page=1)


@pytest.mark.asyncio
async def test_disabled_assistant_uses_catalog_without_a_model_call() -> None:
    """Return grounded keyword results without contacting a hosted model."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _decision_response()

    settings = Settings(_env_file=None, assistant_enabled=False)
    datasets = create_autospec(DatasetService, instance=True)
    datasets.lookup.return_value = CatalogResults(results=[_DATASET])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await DatasetOrchestrator(datasets, client, settings).search("parks")

    assert result.status == "ok"
    assert result.results == [_DATASET]
    assert result.view is None
    assert calls == []
    datasets.lookup.assert_awaited_once_with("parks", page=1)


@pytest.mark.asyncio
@pytest.mark.parametrize("model_available", [True, False])
async def test_lookup_failure_degrades_without_logging_details(
    caplog: pytest.LogCaptureFixture,
    model_available: bool,
) -> None:
    """Keep graph failures out of the response and redact error details from logs."""
    datasets = create_autospec(DatasetService, instance=True)
    failure_details = "private catalog failure details"
    datasets.lookup.side_effect = DataSourceError(failure_details)

    def handler(request: httpx.Request) -> httpx.Response:
        return _decision_response() if model_available else httpx.Response(503)

    query = "Find public parks with private query detail"
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await DatasetOrchestrator(datasets, client, _settings()).search(query)

    assert result.status == "assistant_unavailable"
    assert result.message == "Dataset search is temporarily unavailable. Please try again."
    datasets.lookup.assert_awaited_once()
    assert "Dataset assistant workflow failed" in caplog.text
    assert failure_details not in caplog.text
    assert query not in caplog.text


@pytest.mark.asyncio
async def test_model_rate_limit_is_process_wide_and_expires(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Share one rolling budget across orchestrators and arbitrary client keys."""
    now = [100.0]
    monkeypatch.setattr(decisions_client, "monotonic", lambda: now[0])
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _decision_response()

    settings = _settings(limit=1)
    datasets = create_autospec(DatasetService, instance=True)
    datasets.lookup.return_value = CatalogResults()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        first = DatasetOrchestrator(datasets, client, settings)
        second = DatasetOrchestrator(datasets, client, settings)
        assert (await first.search("parks", client_key="first")).status == "ok"
        now[0] += 59
        fallback = await second.search("parks", client_key="different")
        assert fallback.status == "ok"
        assert fallback.view is None
        assert "Showing Data.gov.sg keyword results" in (fallback.message or "")
        now[0] += 1
        assert (await second.search("parks", client_key="another")).status == "ok"

    assert len(calls) == 2
    assert datasets.lookup.await_count == 3
