"""Tests for normalized upstream provider errors."""

import httpx
import pytest
from backend.exceptions import DataSourceError
from backend.infra.http.http_client import HttpClient


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider_status", "expected_status"),
    [
        (400, 502),
        (408, 503),
        (425, 503),
        (429, 503),
        (500, 503),
    ],
)
@pytest.mark.parametrize("response_type", ["json", "text"])
async def test_provider_http_errors_map_consistently(
    provider_status: int,
    expected_status: int,
    response_type: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            provider_status,
            json={"private": "provider payload"},
            request=request,
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        upstream = HttpClient(client)
        with pytest.raises(DataSourceError) as caught:
            if response_type == "json":
                await upstream.get_json("https://provider.example/resource")
            else:
                await upstream.get_text("https://provider.example/resource")

    assert caught.value.status_code == expected_status
    assert caught.value.detail == (
        f"Upstream provider returned HTTP {provider_status}"
    )


@pytest.mark.asyncio
async def test_provider_timeout_maps_to_gateway_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("private timeout details", request=request)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        upstream = HttpClient(client)
        with pytest.raises(DataSourceError) as caught:
            await upstream.get_json("https://provider.example/resource")

    assert caught.value.status_code == 504
    assert caught.value.detail == "Upstream provider timed out"


@pytest.mark.asyncio
async def test_invalid_provider_json_maps_to_bad_gateway() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json", request=request)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
    ) as client:
        upstream = HttpClient(client)
        with pytest.raises(DataSourceError) as caught:
            await upstream.get_json("https://provider.example/resource")

    assert caught.value.status_code == 502
    assert caught.value.detail == "Upstream provider returned invalid JSON"
