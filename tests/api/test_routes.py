"""API behavior, health, CORS, and validation tests."""

import httpx
from backend.conf.settings import Settings
from backend.main import create_app
from fastapi.testclient import TestClient


def build_client(
    handler,
    *,
    onemap_api_key: str | None = None,
    onemap_email: str | None = None,
    onemap_email_password: str | None = None,
) -> tuple[TestClient, object]:
    settings = Settings(
        _env_file=None,
        cors_origins=["https://dashboard.example"],
        lta_api_key="test-lta-key",
        onemap_api_key=onemap_api_key,
        onemap_email=onemap_email,
        onemap_email_password=onemap_email_password,
        cache_ttl_jitter_ratio=0,
        redis_url=None,
    )
    app = create_app(
        settings,
        http_transport=httpx.MockTransport(handler),
        refresh_speed_cameras_on_startup=False,
    )
    return TestClient(app), app


def test_speed_camera_records_refresh_from_datagov_on_startup() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/action/datastore_search":
            assert (
                request.url.params["resource_id"]
                == "d_983804de2bc016f53e44031d85d1ec8a"
            )
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "result": {
                        "total": 1,
                        "records": [
                            {
                                "type_of_speed_camera": "Fixed Speed Camera",
                                "location": "Test Road",
                                "location_latitude": "1.3",
                                "location_longitude": "103.8",
                            }
                        ],
                    },
                },
            )
        return httpx.Response(200, json={})

    app = create_app(
        Settings(_env_file=None, redis_url=None),
        http_transport=httpx.MockTransport(handler),
    )

    with TestClient(app) as client:
        assert app.state.services.transport.speed_camera_records == (
            {
                "type": "Fixed Speed Camera",
                "location": "Test Road",
                "latitude": 1.3,
                "longitude": 103.8,
            },
        )
        response = client.get("/api/v1/land-transport/road")

    speed_camera = next(
        point
        for point in response.json()["data"]["points"]
        if point["category"] == "speed-camera"
    )
    assert speed_camera["name"] == "Test Road"
    assert speed_camera["detail"] == "Fixed Speed Camera"


def test_speed_camera_startup_refresh_failure_uses_bundled_snapshot() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    app = create_app(
        Settings(_env_file=None, redis_url=None),
        http_transport=httpx.MockTransport(handler),
    )

    with TestClient(app):
        records = app.state.services.transport.speed_camera_records

    assert len(records) == 91
    assert records[0]["location"] == "Ayer Rajah Expressway towards City"


def test_health_and_lifespan_owned_http_client() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    client, app = build_client(handler)
    with client:
        live = client.get("/api/v1/health/live")
        ready = client.get("/api/v1/health/ready")
        assert live.json()["status"] == "ok"
        assert ready.json()["status"] == "ok"
        assert ready.json()["components"]["redis"]["status"] == "disabled"
        assert app.state.http_client.is_closed is False

    assert app.state.http_client.is_closed is True


def test_nearby_search_uses_onemap_auth_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/getToken"):
            return httpx.Response(
                200,
                json={"access_token": "test-onemap-token"},
            )

        assert request.url.path.endswith("/elastic/search")
        assert request.headers["Authorization"] == "test-onemap-token"
        assert request.url.params["searchVal"] == "520877"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "BUILDING": "TEST BLOCK",
                        "ADDRESS": "1 TEST ROAD SINGAPORE 520877",
                        "LATITUDE": "1.35",
                        "LONGITUDE": "103.94",
                    }
                ]
            },
        )

    client, _app = build_client(
        handler,
        onemap_email="test@example.com",
        onemap_email_password="test-password",
    )
    with client:
        response = client.get("/api/v1/nearby/search", params={"q": "520877"})

    assert response.status_code == 200
    assert response.json()["data"][0]["latitude"] == 1.35


def test_nearby_search_fails_clearly_without_onemap_auth() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={})

    client, _app = build_client(handler)
    with client:
        response = client.get("/api/v1/nearby/search", params={"q": "520877"})

    assert response.status_code == 503
    assert response.json()["detail"] == "OneMap authentication is not configured"
    assert calls == 0


def test_cors_allows_only_the_configured_origin() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    client, _app = build_client(handler)
    with client:
        allowed = client.options(
            "/api/v1/health/live",
            headers={
                "Origin": "https://dashboard.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        denied = client.get(
            "/api/v1/health/live",
            headers={"Origin": "https://untrusted.example"},
        )

    assert allowed.status_code == 200
    assert (
        allowed.headers["access-control-allow-origin"]
        == "https://dashboard.example"
    )
    assert "access-control-allow-origin" not in denied.headers


def test_strict_query_and_path_validation_prevents_provider_calls() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={})

    client, _app = build_client(handler)
    with client:
        invalid_code = client.get(
            "/api/v1/land-transport/transit/bus/arrivals",
            params={"bus_stop_code": "1234"},
        )
        invalid_skip = client.get(
            "/api/v1/land-transport/transit/bus/stops",
            params={"skip": "501"},
        )
        invalid_metric = client.get(
            "/api/v1/weather/realtime/temperature",
        )
        invalid_coordinates = client.get(
            "/api/v1/locations/nearby/bus-stops",
            params={"latitude": 91, "longitude": 103.8},
        )

    assert {
        invalid_code.status_code,
        invalid_skip.status_code,
        invalid_metric.status_code,
        invalid_coordinates.status_code,
    } == {422}
    assert calls == 0


def test_provider_error_is_safely_translated() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"secret": "provider details"})

    client, _app = build_client(handler)
    with client:
        response = client.get("/api/v1/land-transport/road/incidents")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Upstream provider returned HTTP 429"
    }
