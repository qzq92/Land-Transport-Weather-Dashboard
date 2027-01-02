"""Tests for the bounded LTA traffic-speed-band endpoint."""

import httpx
from backend.conf.settings import Settings
from backend.main import create_app
from fastapi.testclient import TestClient

ROAD_URL = "/api/v1/land-transport/road/speed-bands"
LTA_SPEED_BANDS_PATH = "/ltaodataservice/v4/TrafficSpeedBands"


def _record(
    link_id: int,
    *,
    start_lat: float = 1.4,
    start_lon: float = 104.1,
    end_lat: float = 1.4,
    end_lon: float = 104.1,
) -> dict[str, int | float | str]:
    """Build one valid LTA speed-band test record."""
    return {
        "LinkID": link_id,
        "RoadName": f"Road {link_id}",
        "RoadCategory": 2,
        "SpeedBand": 4,
        "MinimumSpeed": 30,
        "MaximumSpeed": 39,
        "StartLon": start_lon,
        "StartLat": start_lat,
        "EndLon": end_lon,
        "EndLat": end_lat,
    }


def _client(handler) -> TestClient:
    """Create an app with deterministic provider and cache settings."""
    app = create_app(
        Settings(
            _env_file=None,
            redis_url=None,
            lta_api_key="test-lta-key",
            cache_ttl_jitter_ratio=0,
        ),
        http_transport=httpx.MockTransport(handler),
        refresh_speed_cameras_on_startup=False,
    )
    return TestClient(app)


def test_speed_bands_page_and_filter_viewport_crossing_segments() -> None:
    """Page the full feed, keep crossing links, and authenticate upstream."""
    requests: list[httpx.Request] = []
    first_page = [
        _record(
            1,
            start_lat=1.29,
            start_lon=103.79,
            end_lat=1.32,
            end_lon=103.82,
        ),
        *[_record(index) for index in range(2, 501)],
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == LTA_SPEED_BANDS_PATH:
            assert request.headers["AccountKey"] == "test-lta-key"
            skip = int(request.url.params.get("$skip", "0"))
            return httpx.Response(
                200,
                json={
                    "value": (
                        first_page
                        if skip == 0
                        else [_record(501, start_lat=1.305, start_lon=103.805)]
                    )
                },
            )
        return httpx.Response(200, json={})

    with _client(handler) as client:
        response = client.get(
            ROAD_URL,
            params={
                "south": 1.30,
                "west": 103.80,
                "north": 1.31,
                "east": 103.81,
                "zoom": 15,
            },
        )

    assert response.status_code == 200
    segments = response.json()["data"]["segments"]
    assert {segment["link_id"] for segment in segments} == {1, 501}
    skips = {request.url.params["$skip"] for request in requests}
    assert {"0", "500"} <= skips
    assert all(int(skip) % 500 == 0 for skip in skips)
    assert all(request.headers["AccountKey"] == "test-lta-key" for request in requests)
    assert "test-lta-key" not in response.text


def test_speed_bands_rejects_broad_or_low_zoom_viewports_without_fetching() -> None:
    """Reject invalid viewport requests before asking LTA for data."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"value": []})

    with _client(handler) as client:
        low_zoom = client.get(
            ROAD_URL,
            params={
                "south": 1.30,
                "west": 103.80,
                "north": 1.31,
                "east": 103.81,
                "zoom": 14,
            },
        )
        broad_view = client.get(
            ROAD_URL,
            params={
                "south": 1.15,
                "west": 103.58,
                "north": 1.48,
                "east": 104.15,
                "zoom": 15,
            },
        )

    assert low_zoom.status_code == 422
    assert broad_view.status_code == 422
    assert requests == []


def test_speed_bands_reuses_the_snapshot_for_viewport_changes() -> None:
    """Avoid repeated LTA paging while the user pans the map."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"value": [_record(1)]})

    with _client(handler) as client:
        first = client.get(
            ROAD_URL,
            params={
                "south": 1.30,
                "west": 103.80,
                "north": 1.31,
                "east": 103.81,
                "zoom": 15,
            },
        )
        second = client.get(
            ROAD_URL,
            params={
                "south": 1.32,
                "west": 103.82,
                "north": 1.33,
                "east": 103.83,
                "zoom": 15,
            },
        )

    assert first.status_code == second.status_code == 200
    assert len(requests) == 1
    assert second.json()["meta"]["state"] == "hit"


def test_speed_bands_rejects_invalid_provider_records() -> None:
    """Return a safe provider error instead of caching invalid geometry."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"value": [_record(1, start_lat=95)]},
        )

    with _client(handler) as client:
        response = client.get(
            ROAD_URL,
            params={
                "south": 1.30,
                "west": 103.80,
                "north": 1.31,
                "east": 103.81,
                "zoom": 15,
            },
        )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "LTA TrafficSpeedBands contained invalid records"
    )


def test_speed_bands_rejects_oversized_provider_page() -> None:
    """Bound each parsed provider page before validating its records."""
    oversized_record = _record(1)
    oversized_record["unexpected"] = "x" * 1_048_577

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"value": [oversized_record]},
        )

    with _client(handler) as client:
        response = client.get(
            ROAD_URL,
            params={
                "south": 1.30,
                "west": 103.80,
                "north": 1.31,
                "east": 103.81,
                "zoom": 15,
            },
        )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "LTA TrafficSpeedBands page exceeded safe limits"
    )
