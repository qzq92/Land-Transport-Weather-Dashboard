"""Verify catalog reuse, sample normalization, and bounded network behavior."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from backend.conf.settings import Settings
from backend.exceptions import DataSourceError
from backend.features.datasets import preview_data, spatial_download
from backend.features.datasets.service import DatasetService
from backend.infra.cache.redis import JsonCache
from backend.infra.http.http_client import HttpClient

_CSV_ID = "d_983804de2bc016f53e44031d85d1ec8a"
_GEO_ID = "d_99b71f5d34cf57a3a592fbfdef1f42b6"
_PDF_ID = "d_" + "1" * 32
_MISSING_ID = "d_" + "0" * 32
_STORAGE = "s3.ap-southeast-1.amazonaws.com"
_STORAGE_PATH = f"/blobs.data.gov.sg/{_GEO_ID}.geojson"
_STORAGE_URL = f"https://{_STORAGE}{_STORAGE_PATH}?X-Amz-Signature=synthetic-signature"
_SOURCE_URL = f"https://data.gov.sg/datasets/{_GEO_ID}/view"


class _MemoryRedis:
    """Provide the cache's Redis interface without a network dependency."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def get(self, name: str) -> str | None:
        return self.values.get(name)

    async def set(
        self, name: str, value: str, *, ex: int | None = None, nx: bool = False
    ) -> bool:
        if nx and name in self.values:
            return False
        self.values[name] = value
        return True

    async def delete(self, *names: str) -> int:
        return sum(self.values.pop(name, None) is not None for name in names)

    async def eval(self, script: str, numkeys: int, *keys_and_args: str) -> int:
        key, token = keys_and_args
        return await self.delete(key) if self.values.get(key) == token else 0


@asynccontextmanager
async def _service(
    handler: Callable[[httpx.Request], httpx.Response | Awaitable[httpx.Response]],
    **overrides: Any,
) -> AsyncIterator[DatasetService]:
    settings = Settings(_env_file=None, data_gov_api_key="test-key", **overrides)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
        headers={"X-API-Key": "client-default-key"},
        cookies={"session": "client-cookie"},
        auth=("synthetic-user", "synthetic-password"),
    ) as client:
        yield DatasetService(
            HttpClient(client), JsonCache(_MemoryRedis(), settings), settings
        )


def _entry(
    dataset_id: str, title: str, dataset_format: str, **extra: Any
) -> dict[str, Any]:
    return {
        "datasetId": dataset_id,
        "name": title,
        "format": dataset_format,
        "lastUpdatedAt": "2024-06-06T14:50:11+08:00",
        **extra,
    }


def _detail(dataset_id: str, title: str, fmt: str, **extra: Any) -> httpx.Response:
    return httpx.Response(
        200, json={"code": 0, "data": _entry(dataset_id, title, fmt, **extra)}
    )


def _poll(url: str = _STORAGE_URL) -> httpx.Response:
    return httpx.Response(200, json={"code": 0, "data": {"url": url}})


def _feature(data: Any, **properties: Any) -> dict[str, Any]:
    return {"type": "Feature", "properties": properties, "geometry": data}


@pytest.mark.asyncio
async def test_lookup_reuses_pages_across_queries_and_only_fetches_metadata() -> None:
    """Different terms share the same catalog cache and continue at page four."""
    pages = []
    records = {
        1: [_entry(_GEO_ID, "Parks", "GEOJSON", managedByAgencyName="Health Board")],
        2: [_entry(_PDF_ID, "Closed Parks", "PDF", status="inactive")],
        3: [_entry(_CSV_ID, "Speed Cameras", "CSV", status="active")],
        4: [_entry(_PDF_ID, "Annual report", "PDF")],
    }

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api-production.data.gov.sg"
        assert request.url.path == "/v2/public/api/datasets"
        assert request.headers["X-API-Key"] == "test-key"
        page = int(request.url.params["page"])
        pages.append(page)
        return httpx.Response(
            200,
            json={"code": page % 2, "data": {"datasets": records[page], "pages": 4}},
        )

    async with _service(respond) as service:
        assert not pages
        first = await service.lookup("PARKS health GeoJSON", format_filter="geojson")
        assert [dataset.dataset_id for dataset in first.results] == [_GEO_ID]
        assert first.results[0].agency == "Health Board"
        assert first.next_page == 4
        second = await service.lookup("speed csv")
        assert second.results[0].live_url == "/land-transport/road"
        assert pages == [1, 2, 3]
        empty = await service.lookup("report")
        assert empty.results == []
        assert empty.next_page == 4
        continued = await service.lookup("report", page=empty.next_page)
        assert continued.results[0].dataset_id == _PDF_ID
        assert continued.next_page is None
        assert pages == [1, 2, 3, 4]


@pytest.mark.asyncio
async def test_lookup_ranks_distinct_terms_across_a_bounded_batch() -> None:
    """Rank the strongest match first and keep ties in upstream order."""
    pages = []
    records = {
        1: [
            _entry(_PDF_ID, "School Locations", "PDF"),
            _entry(_GEO_ID, "School Sites", "GEOJSON"),
        ],
        2: [_entry(_MISSING_ID, "Household Expenditure Data", "CSV")],
        3: [_entry(_CSV_ID, "School Enrolment by Year", "CSV")],
        4: [_entry("d_" + "2" * 32, "School Enrolment Trends", "CSV")],
    }

    def respond(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        pages.append(page)
        return httpx.Response(
            200, json={"code": 0, "data": {"datasets": records[page], "pages": 4}}
        )

    query = "Please show me school enrolment data"
    async with _service(respond) as service:
        first = await service.lookup(query)
        assert [dataset.dataset_id for dataset in first.results] == [
            _CSV_ID,
            _PDF_ID,
            _GEO_ID,
        ]
        assert pages == [1, 2, 3]
        assert first.next_page == 4
        continued = await service.lookup(query, page=first.next_page)
        assert [dataset.title for dataset in continued.results] == [
            "School Enrolment Trends"
        ]
        assert continued.next_page is None


@pytest.mark.asyncio
async def test_exact_lookup_and_unsupported_preview_share_metadata() -> None:
    """Lookup accepts canonical locators but does not touch payload endpoints."""
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api-production.data.gov.sg"
        assert request.url.path.endswith("/metadata")
        requests.append(request.url.path)
        if _MISSING_ID in request.url.path:
            return httpx.Response(404)
        return _detail(_PDF_ID, "Annual report", "PDF", managedBy="Official Agency")

    async with _service(respond) as service:
        lookup = await service.lookup(
            f"https://data.gov.sg/collections/119/datasets/{_PDF_ID}/view?ref=example"
        )
        assert lookup.results[0].agency == "Official Agency"
        assert lookup.results == (await service.lookup(_PDF_ID.upper())).results
        assert not (await service.lookup(_PDF_ID, format_filter="csv")).results
        assert not (
            await service.lookup(f"https://other.test/datasets/{_PDF_ID}/view")
        ).results
        preview = await service.preview(_PDF_ID)
        assert preview.rows == []
        assert (
            preview.dataset.source_url == f"https://data.gov.sg/datasets/{_PDF_ID}/view"
        )
        assert "cannot be previewed" in (preview.message or "")
        assert requests == [f"/v2/public/api/datasets/{_PDF_ID}/metadata"]
        assert not (await service.lookup(_MISSING_ID)).results
        with pytest.raises(DataSourceError) as error:
            await service.preview(_MISSING_ID)
        assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_csv_uses_datastore_limit_and_normalizes_fields() -> None:
    """Typed CSV values and explicit coordinate columns are returned as a sample."""
    datastore_requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadata"):
            return _detail(_CSV_ID, "Speed Cameras", "CSV")
        assert request.url.host == "data.gov.sg"
        assert request.url.path == "/api/action/datastore_search"
        assert dict(request.url.params) == {"resource_id": _CSV_ID, "limit": "200"}
        datastore_requests.append(request)
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {
                    "total": 275,
                    "fields": [
                        {"id": "location", "type": "text"},
                        {"id": "lat", "type": "numeric"},
                        {"id": "longitude", "type": "float8"},
                        {"id": "recorded", "type": "date"},
                        {"id": "active", "type": "bool"},
                    ],
                    "records": [
                        {
                            "location": "0042",
                            "lat": "1.25",
                            "longitude": 103.8,
                            "recorded": "2026-01-02",
                            "active": "false",
                        },
                        {
                            "location": "0043",
                            "lat": "no location",
                            "longitude": "2",
                            "recorded": None,
                            "active": True,
                        },
                    ],
                },
            },
        )

    async with _service(respond) as service:
        preview = await service.preview(_CSV_ID)
        assert await service.preview(_CSV_ID) == preview
    assert len(datastore_requests) == 1
    assert [field.kind for field in preview.fields] == [
        "string",
        "number",
        "number",
        "date",
        "boolean",
    ]
    assert preview.rows[0] == {
        "location": "0042",
        "lat": 1.25,
        "longitude": 103.8,
        "recorded": "2026-01-02",
        "active": False,
    }
    assert preview.total_rows == 275 and preview.truncated
    assert [geometry.model_dump() for geometry in preview.geometries] == [
        {"row_index": 0, "type": "Point", "coordinates": [103.8, 1.25]}
    ]


@pytest.mark.asyncio
async def test_geojson_validates_coordinates_and_keeps_signing_query_private(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Only vetted storage receives a download request and never app credentials."""
    caplog.set_level(logging.INFO, logger="httpx")
    downstream_requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadata"):
            return _detail(_GEO_ID, "Parks", "GEOJSON")
        if request.url.path.endswith("/poll-download"):
            assert request.url.host == "api-open.data.gov.sg"
            assert request.headers["X-API-Key"] == "test-key"
            return _poll()
        assert request.url.host == _STORAGE
        assert request.url.path == _STORAGE_PATH
        assert request.url.params["X-Amz-Signature"] == "synthetic-signature"
        assert {"authorization", "cookie", "x-api-key"}.isdisjoint(request.headers)
        downstream_requests.append(request)
        return httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "features": [
                    _feature(
                        {"type": "Point", "coordinates": [360, 1]}, name="Bad point"
                    ),
                    _feature(
                        {
                            "type": "Polygon",
                            "coordinates": [[[103, 1], [104, 1], [104, 2], [103, 1]]],
                        },
                        name="Area",
                        visitors=5,
                        updated="2024-06-01",
                        nested={"hidden": "value"},
                    ),
                    _feature(None, name="No location"),
                ],
            },
        )

    async with _service(respond) as service:
        preview = await service.preview(_GEO_ID)
        assert await service.preview(_GEO_ID) == preview
    assert len(downstream_requests) == 1
    assert preview.total_rows == 3 and not preview.truncated
    assert [geometry.row_index for geometry in preview.geometries] == [1]
    assert preview.geometries[0].type == "Polygon"
    assert preview.rows[1]["nested"] is None
    assert {field.name: field.kind for field in preview.fields}["updated"] == "date"
    assert "synthetic-signature" not in caplog.text
    assert "synthetic-signature" not in preview.model_dump_json()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    [
        f"http://{_STORAGE}{_STORAGE_PATH}",
        f"https://{_STORAGE}.other.test{_STORAGE_PATH}",
        f"https://{_STORAGE}@other.test{_STORAGE_PATH}",
        f"https://{_STORAGE}:443{_STORAGE_PATH}",
        f"https://{_STORAGE}{_STORAGE_PATH}/../{_GEO_ID}.geojson",
        f"https://{_STORAGE}/other-bucket/{_GEO_ID}.geojson",
        f"https://{_STORAGE}/blobs.data.gov.sg/{_CSV_ID}.geojson",
    ],
)
async def test_geojson_rejects_unvetted_targets(target: str) -> None:
    """A poll result cannot select a different origin, bucket, or dataset."""

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadata"):
            return _detail(_GEO_ID, "Parks", "GEOJSON")
        assert request.url.path.endswith("/poll-download")
        return _poll(target)

    async with _service(respond) as service:
        preview = await service.preview(_GEO_ID)
    assert preview.message and preview.rows == []
    assert preview.dataset.source_url == _SOURCE_URL


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["poll", "storage"])
async def test_geojson_does_not_follow_redirects(stage: str) -> None:
    """Neither a poll redirect nor a storage redirect bypasses URL validation."""

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadata"):
            return _detail(_GEO_ID, "Parks", "GEOJSON")
        redirected = httpx.Response(
            302, headers={"Location": "https://other.test/redirect"}
        )
        if request.url.path.endswith("/poll-download"):
            return redirected if stage == "poll" else _poll()
        assert request.url.host == _STORAGE
        return redirected

    async with _service(respond) as service:
        preview = await service.preview(_GEO_ID)
    assert preview.message and not preview.geometries


class _ChunkedBody(httpx.AsyncByteStream):
    """Simulate a server that does not advertise a response length."""

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b"x" * 64
        yield b"y" * 65
        pytest.fail("The stream was not cancelled at the byte limit")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure", ["metadata-size", "declared-size", "stream-size", "encoded"]
)
async def test_geojson_byte_limits(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Size hints and streamed bytes are bounded without decompressing data."""
    monkeypatch.setattr(spatial_download, "MAX_GEOJSON_BYTES", 128)

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadata"):
            size = 10_000_000 if failure == "metadata-size" else None
            return _detail(_GEO_ID, "Parks", "GEOJSON", datasetSize=size)
        assert failure != "metadata-size"
        if request.url.path.endswith("/poll-download"):
            return _poll()
        if failure == "declared-size":
            return httpx.Response(
                200, headers={"Content-Length": "129"}, stream=_ChunkedBody()
            )
        if failure == "encoded":
            return httpx.Response(
                200, headers={"Content-Encoding": "gzip"}, stream=_ChunkedBody()
            )
        return httpx.Response(200, stream=_ChunkedBody())

    async with _service(respond) as service:
        preview = await service.preview(_GEO_ID)
    assert preview.message and preview.dataset.source_url == _SOURCE_URL
    assert preview.truncated == (failure != "encoded")
    assert preview.rows == []


@pytest.mark.asyncio
async def test_geojson_caps_features_and_vertices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A larger collection yields a sample unless even its retained geometry is too large."""
    features = [
        _feature({"type": "Point", "coordinates": [103, 1]}, name=f"Feature {i}")
        for i in range(3)
    ]
    monkeypatch.setattr(preview_data, "_FEATURE_LIMIT", 2)

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadata"):
            return _detail(_GEO_ID, "Parks", "GEOJSON")
        if request.url.path.endswith("/poll-download"):
            return _poll()
        return httpx.Response(
            200, json={"type": "FeatureCollection", "features": features}
        )

    async with _service(respond) as service:
        preview = await service.preview(_GEO_ID)
    assert len(preview.rows) == 2 and len(preview.geometries) == 2
    assert preview.total_rows == 3 and preview.truncated and preview.message

    monkeypatch.setattr(preview_data, "_VERTEX_LIMIT", 1)
    async with _service(respond) as service:
        preview = await service.preview(_GEO_ID)
    assert not preview.geometries and "too many vertices" in (preview.message or "")
    assert preview.truncated


@pytest.mark.asyncio
async def test_geojson_rejects_slow_storage_response() -> None:
    """The preview enforces a wall-clock budget after selection."""

    async def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/metadata"):
            return _detail(_GEO_ID, "Parks", "GEOJSON")
        if request.url.path.endswith("/poll-download"):
            return _poll()
        await asyncio.sleep(10)
        pytest.fail("Slow storage response was not cancelled")

    async with _service(respond, http_timeout_seconds=0.05) as service:
        preview = await service.preview(_GEO_ID)
    assert "timed out" in (preview.message or "")
    assert preview.dataset.source_url == _SOURCE_URL
