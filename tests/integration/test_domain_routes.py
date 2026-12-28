"""Integration tests across routers, services, cache, and mocked HTTP."""

import httpx
import pytest
from backend.conf.settings import Settings
from backend.main import create_app
from fastapi.testclient import TestClient


def make_app(handler):
    settings = Settings(
        _env_file=None,
        cors_origins=["https://dashboard.example"],
        lta_api_key="lta-test",
        onemap_api_key="onemap-test",
        data_gov_api_key="data-test",
    )
    return create_app(
        settings,
        http_transport=httpx.MockTransport(handler),
        refresh_speed_cameras_on_startup=False,
    )


def test_all_domain_route_families_use_mocked_providers() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/weather-radar-images/70km"):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "projection": {
                            "type": "Azimuthal Equidistant",
                            "center": {"longitude": 103.97, "latitude": 1.35},
                        },
                        "boundaryBox": {
                            "upperLeft": {
                                "longitude": 103.34,
                                "latitude": 1.98,
                            },
                            "lowerRight": {
                                "longitude": 104.60,
                                "latitude": 0.72,
                            },
                            "crs": "EPSG:4326",
                        },
                        "records": [
                            {
                                "timestamp": "2026-11-26T22:15:00+08:00",
                                "updatedTimestamp": "2026-11-26T22:14:13+08:00",
                                "image": {
                                    "url": "https://images.example/radar.png",
                                    "urlExpiresAt": "2026-11-26T22:37:50+08:00",
                                    "range": "70km",
                                    "format": "png",
                                },
                            }
                        ],
                    }
                },
            )
        if "/poll-download" in request.url.path:
            return httpx.Response(
                200,
                json={"data": {"url": "https://download.example/clusters.json"}},
            )
        if request.url.host == "download.example":
            return httpx.Response(
                200,
                json={"type": "FeatureCollection", "features": []},
            )
        return httpx.Response(
            200,
            json={
                "path": request.url.path,
                "query": dict(request.url.params),
            },
        )

    app = make_app(handler)
    road = "/api/v1/land-transport/road"
    transit = "/api/v1/land-transport/transit"
    routes = [
        ("/api/v1/locations/search", {"q": "City Hall"}),
        (
            "/api/v1/locations/nearby/bus-stops",
            {"latitude": 1.29, "longitude": 103.85},
        ),
        ("/api/v1/weather/realtime/rainfall", None),
        ("/api/v1/weather/radar/70km", None),
        ("/api/v1/weather/forecasts/2-hour", None),
        ("/api/v1/weather/forecasts/4-day", None),
        ("/api/v1/environment/indices/psi", None),
        ("/api/v1/environment/indices/uv", None),
        ("/api/v1/environment/indices/wbgt", None),
        ("/api/v1/environment/clusters/dengue", None),
        (road, None),
        (f"{road}/cameras", None),
        (f"{road}/incidents", None),
        (f"{road}/travel-times", None),
        (f"{road}/taxis", None),
        (f"{road}/carparks", None),
        (f"{road}/vms", None),
        (f"{road}/faulty-lights", None),
        (f"{road}/ev/chargers", {"postal_code": "018956"}),
        (f"{transit}/bus/locations", None),
        (f"{transit}/bus/routes", {"service_no": "36"}),
        (f"{transit}/bus/stops", None),
        (f"{transit}/bus/arrivals", {"bus_stop_code": "01012"}),
        (f"{transit}/bus/services", None),
        (f"{transit}/rail/status", None),
        (f"{transit}/rail/banner", None),
        (f"{transit}/rail/crowding", {"train_line": "EWL"}),
        (f"{transit}/rail/forecast", {"train_line": "EWL"}),
        (f"{transit}/crowding", {"train_line": "EWL"}),
        (f"{transit}/crowding/forecast", {"train_line": "EWL"}),
        (f"{transit}/buses", {"stop_code": "01012", "service_no": "36"}),
        ("/api/v1/weather/realtime", None),
        ("/api/v1/environment", None),
        ("/api/v1/nearby/search", {"q": "City Hall"}),
        (
            "/api/v1/nearby",
            {"latitude": 1.29, "longitude": 103.85},
        ),
    ]

    with TestClient(app) as client:
        for path, params in routes:
            response = client.get(path, params=params)
            assert response.status_code == 200, path
            assert response.json()["meta"]["state"] == "bypass", path

    nearby_request = next(
        item for item in requests if "getNearestBusStops" in item.url.path
    )
    assert nearby_request.headers["Authorization"] == "onemap-test"
    lta_request = next(
        item for item in requests if item.url.path.endswith("/TrafficIncidents")
    )
    assert lta_request.headers["AccountKey"] == "lta-test"
    radar_request = next(
        item
        for item in requests
        if item.url.path.endswith("/weather-radar-images/70km")
    )
    assert dict(radar_request.url.params) == {"date": "", "paginationToken": ""}
    assert radar_request.headers["X-Api-Key"] == "data-test"
    nearby_lta_paths = {item.url.path for item in requests}
    assert {
        "/ltaodataservice/BusStops",
        "/ltaodataservice/TaxiStands",
        "/ltaodataservice/v3/BicycleParking",
        "/ltaodataservice/CarParkAvailabilityv2",
        "/ltaodataservice/EVCBatch",
    } <= nearby_lta_paths
    bicycle_request = next(
        item
        for item in requests
        if item.url.path.endswith("/v3/BicycleParking")
    )
    assert float(bicycle_request.url.params["Dist"]) == 2.0
    assert bicycle_request.headers["AccountKey"] == "lta-test"


_FORECAST_PATHS = {
    "2-hour": "/v1/environment/2-hour-weather-forecast",
    "24-hour": "/v2/real-time/api/twenty-four-hr-forecast",
    "4-day": "/v2/real-time/api/four-day-outlook",
}
_FORECAST_ROUTE = "/api/v1/weather/forecasts"


def test_weather_forecasts_aggregate_all_display_payloads() -> None:
    """Return each provider's display data and cache metadata under its period.

    Returns:
        None.

    Examples:
        Run with ``pytest -k aggregate_all_display_payloads``.
    """
    payloads = {
        "2-hour": {
            "items": [
                {"forecasts": [{"area": "Bedok", "forecast": "Light Rain"}]}
            ]
        },
        "24-hour": {
            "code": 0,
            "data": {
                "records": [
                    {
                        "general": {
                            "forecast": {"text": "Thundery Showers"},
                            "temperature": {"low": 24, "high": 33},
                        },
                        "periods": [
                            {
                                "timePeriod": {"text": "Evening"},
                                "regions": {"east": {"text": "Light Rain"}},
                            }
                        ],
                    }
                ]
            },
        },
        "4-day": {
            "code": 0,
            "data": {
                "records": [
                    {
                        "forecasts": [
                            {"day": day, "forecast": {"text": "Cloudy"}}
                            for day in ("Tuesday", "Wednesday", "Thursday", "Friday")
                        ]
                    }
                ]
            },
        },
    }
    upstream = {path: payloads[period] for period, path in _FORECAST_PATHS.items()}
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=upstream[request.url.path])

    app = make_app(handler)
    with TestClient(app) as client:
        response = client.get(_FORECAST_ROUTE)

    body = response.json()
    assert response.status_code == 200
    assert {period: feed["data"] for period, feed in body["data"].items()} == payloads
    assert body["errors"] == {}
    assert body["generated_at"]
    assert sorted(request.url.path for request in requests) == sorted(
        _FORECAST_PATHS.values()
    )
    metadata = [feed["meta"] for feed in body["data"].values()]
    assert all(meta["state"] == "bypass" for meta in metadata)
    assert len({meta["key"] for meta in metadata}) == len(_FORECAST_PATHS)


@pytest.mark.parametrize("failed_period", _FORECAST_PATHS)
def test_weather_forecasts_keep_successes_when_one_feed_fails(
    failed_period: str,
) -> None:
    """Preserve the other two horizons when any one provider fails.

    Args:
        failed_period: Horizon whose provider returns an HTTP 503.

    Returns:
        None.

    Examples:
        Run with ``pytest -k forecasts_keep_successes``.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == _FORECAST_PATHS[failed_period]:
            return httpx.Response(503, json={"message": "provider unavailable"})
        return httpx.Response(200, json={"source": request.url.path})

    app = make_app(handler)
    with TestClient(app) as client:
        response = client.get(_FORECAST_ROUTE)

    body = response.json()
    assert response.status_code == 200
    assert set(body["data"]) == set(_FORECAST_PATHS) - {failed_period}
    assert set(body["errors"]) == {failed_period}
    assert "503" in body["errors"][failed_period]


def test_legacy_land_transport_api_routes_are_not_aliased() -> None:
    """Verify that retired road and transit URLs return 404."""
    app = make_app(lambda _request: httpx.Response(200, json={}))
    with TestClient(app) as client:
        for path in (
            "/api/v1/transport",
            "/api/v1/transport/cameras",
            "/api/v1/transit/crowding",
            "/api/v1/transit/rail/banner",
        ):
            assert client.get(path, follow_redirects=False).status_code == 404, path


def test_weather_radar_rejects_malformed_provider_payload() -> None:
    app = make_app(
        lambda _request: httpx.Response(200, json={"data": {"records": []}})
    )

    with TestClient(app) as client:
        response = client.get("/api/v1/weather/radar/70km")

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Weather radar provider returned an invalid payload"
    )


def test_dashboard_keeps_partial_results_when_one_provider_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/TrafficIncidents"):
            return httpx.Response(500, json={"message": "failed"})
        return httpx.Response(200, json={"source": request.url.path})

    app = make_app(handler)
    with TestClient(app) as client:
        response = client.get("/api/v1/dashboard")

    body = response.json()
    assert response.status_code == 200
    assert "incidents" in body["errors"]
    assert {
        "metrics",
        "alerts",
        "map_points",
        "checkpoint_cameras",
        "rail_status",
        "operations",
    } == set(body["data"])
    assert {
        "Temperature",
        "Rainfall",
        "Humidity",
        "Wind speed",
    } <= {metric["label"] for metric in body["data"]["metrics"]}


def test_crowding_route_labels_records_with_requested_train_line() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/PCDRealTime"):
            assert request.url.params["TrainLine"] == "CCL"
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "Station": "CC31 CANTONMENT MRT STATION",
                            "CrowdLevel": "low",
                            "StartTime": "2026-09-12T00:00:00",
                            "EndTime": "2026-09-12T00:10:00",
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"value": []})

    app = make_app(handler)
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/land-transport/transit/crowding",
            params={"train_line": "CCL"},
        )

    assert response.status_code == 200
    reading = response.json()["data"]["readings"][0]
    assert reading["line"] == "CCL"
    assert reading["station"] == "CC31"
    assert reading["station_name"] == "CANTONMENT MRT STATION"
    assert reading["start_time"] == "2026-09-12T00:00:00"
    assert reading["end_time"] == "2026-09-12T00:10:00"


def test_crowding_forecast_route_uses_pcd_forecast() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/PCDForecast"):
            assert request.url.params["TrainLine"] == "CCL"
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "Date": "2026-09-12T00:00:00+08:00",
                            "Stations": [
                                {
                                    "Station": "CE1",
                                    "Interval": [
                                        {
                                            "Start": "2026-09-12T08:00:00+08:00",
                                            "CrowdLevel": "m",
                                        }
                                    ],
                                }
                            ],
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"value": []})

    app = make_app(handler)
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/land-transport/transit/crowding/forecast",
            params={"train_line": "CCL"},
        )

    assert response.status_code == 200
    reading = response.json()["data"]["readings"][0]
    assert reading["line"] == "CCL"
    assert reading["station"] == "CE1"
    assert reading["station_name"] == "BAYFRONT MRT STATION"
    assert reading["level"] == "moderate"
    assert reading["start_time"] == "2026-09-12T08:00:00+08:00"
    assert reading["end_time"] == "2026-09-12T08:30:00+08:00"


def test_healthcare_wait_times_route_normalizes_official_pages() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/ttsh/ed-queue-status"):
            return httpx.Response(
                200,
                text=(
                    '<div class="s-edq-primary-card__block">'
                    "<span>Number of Patients waiting to be seen</span>"
                    "<span>2</span><span>Patients</span>"
                    "<span>No. of Patients Awaiting Consultation</span>"
                    "</div>"
                    '<div class="s-edq-primary-card__block">'
                    "<span>Waiting time to see doctor</span>"
                    "<span>10</span><span>mins</span>"
                    "<span>Average Consult Wait Time</span>"
                    "</div>"
                    '<p>Last updated at <span class="last_Updated_Date">31 Oct 2026</span>'
                    '<span class="last_Updated_Time">08:20 PM</span>. Refresh.</p>'
                ),
            )
        if request.url.path.endswith("/wh/for-patients-visitors/emergency-care"):
            return httpx.Response(
                200,
                text=(
                    "<p>Number of patients in queue 3 Patients</p>"
                    "<p>Waiting time to see doctor 8 mins</p>"
                    "<p>Last updated at 31 Oct 2026 08:15 PM. Refresh.</p>"
                ),
            )
        if request.url.path.endswith("/ktph/i-want-to/visit-a-e"):
            return httpx.Response(
                200,
                text=(
                    '<div class="s-edq-primary-card__block">'
                    "<span>Number of Patients waiting</span>"
                    "<span>8</span><span>Patients</span>"
                    "<span>No. of Patients Awaiting Consultation</span>"
                    "</div>"
                    '<div class="s-edq-primary-card__block">'
                    "<span>Waiting time to see doctor</span>"
                    "<span>41</span><span>mis</span>"
                    "<span>Average Consult Wait Time</span>"
                    "</div>"
                    '<p>last updated at <span id="last_Updated_Date">31 Oct 2026</span>'
                    '<span id="last_Updated_Time">08:18 PM</span>. Refresh.</p>'
                ),
            )
        return httpx.Response(
            200,
            text=(
                "<table><tr><th></th><th>Alexandra Hospital</th></tr>"
                "<tr><td>Number of Patients Waiting for Consult</td>"
                "<td>1 patient(s)</td></tr>"
                "<tr><td>Estimated Wait Time to See Doctor</td>"
                "<td>1 hour(s)</td></tr></table>"
                "<p>Last updated at 25 Oct 2026, 03:02:09 AM.</p>"
                "<p>The wait times shown are estimates and provided "
                "for informational purposes.</p>"
                "<p>1E Kent Ridge Road, NUHS Tower Block, Singapore 119228</p>"
            ),
        )

    app = make_app(handler)
    with TestClient(app) as client:
        response = client.get("/api/v1/healthcare/wait-times")

    assert response.status_code == 200
    facilities = response.json()["data"]["facilities"]
    assert {facility["hospital"] for facility in facilities} == {
        "Tan Tock Seng Hospital",
        "Woodlands Health",
        "Khoo Teck Puat Hospital",
        "Alexandra Hospital",
    }
    ttsh = next(
        facility
        for facility in facilities
        if facility["hospital"] == "Tan Tock Seng Hospital"
    )
    assert ttsh["patients_waiting"] == 2
    assert ttsh["wait_to_doctor"] == "10 mins"
    assert ttsh["wait_to_doctor_minutes"] == 10
    assert ttsh["source_url"].endswith("/ttsh/ed-queue-status")
    assert ttsh["updated_at"] == "31 Oct 2026 08:20 PM"
    woodlands = next(
        facility
        for facility in facilities
        if facility["hospital"] == "Woodlands Health"
    )
    assert woodlands["patients_waiting"] == 3
    assert woodlands["wait_to_doctor"] == "8 mins"
    assert woodlands["wait_to_doctor_minutes"] == 8
    assert woodlands["updated_at"] == "31 Oct 2026 08:15 PM"
    ktph = next(
        facility
        for facility in facilities
        if facility["hospital"] == "Khoo Teck Puat Hospital"
    )
    assert ktph["patients_waiting"] == 8
    assert ktph["wait_to_doctor"] == "41 mins"
    assert ktph["wait_to_doctor_minutes"] == 41
    assert ktph["updated_at"] == "31 Oct 2026 08:18 PM"
    nuhs = next(
        facility
        for facility in facilities
        if facility["hospital"] == "Alexandra Hospital"
    )
    assert nuhs["updated_at"] == "25 Oct 2026, 03:02:09 AM"


def test_nearby_view_uses_lta_datamall_not_onemap() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        path = request.url.path
        if path.endswith("/BusStops"):
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "BusStopCode": "01012",
                            "RoadName": "Victoria St",
                            "Description": "Hotel Grand Pacific",
                            "Latitude": 1.29685,
                            "Longitude": 103.853,
                        }
                    ]
                },
            )
        if path.endswith("/TaxiStands"):
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "TaxiCode": "S0001",
                            "Latitude": 1.294,
                            "Longitude": 103.858,
                            "Name": "Bugis Junction",
                            "Type": "Stand",
                        }
                    ]
                },
            )
        if path.endswith("/CarParkAvailabilityv2"):
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "CarParkID": "A12",
                            "Development": "Suntec City",
                            "Location": "1.29375 103.85718",
                            "AvailableLots": 120,
                        }
                    ]
                },
            )
        if path.endswith("/v3/BicycleParking"):
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "Description": "Raffles City",
                            "Latitude": 1.2936,
                            "Longitude": 103.853,
                        }
                    ]
                },
            )
        if path.endswith("/EVCBatch"):
            return httpx.Response(
                200,
                json={"Link": "https://download.example/ev.json"},
            )
        if "/poll-download" in path:
            return httpx.Response(
                200,
                json={"data": {"url": "https://download.example/amenity.json"}},
            )
        if request.url.path.endswith("/ev.json"):
            return httpx.Response(
                200,
                json={
                    "value": [
                        {
                            "locationId": "EV1",
                            "name": "Suntec charger",
                            "latitude": 1.294,
                            "longtitude": 103.857,
                        }
                    ]
                },
            )
        if request.url.host == "download.example":
            return httpx.Response(
                200,
                json={"type": "FeatureCollection", "features": []},
            )
        return httpx.Response(200, json={"value": []})

    app = make_app(handler)
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/nearby",
            params={"latitude": 1.29375, "longitude": 103.85718, "radius": 800},
        )

    assert response.status_code == 200
    places = response.json()["data"]["places"]
    by_category = {place["category"] for place in places}
    names = {place["name"] for place in places}
    assert {
        "bus-stops",
        "taxi-stands",
        "carparks",
        "bicycle-parking",
        "ev-charging",
        "mrt-stations",
    } <= by_category
    assert {
        "Hotel Grand Pacific",
        "Bugis Junction",
        "Suntec City",
        "Raffles City",
        "Suntec charger",
        "CITY HALL MRT STATION",
    } <= names
    assert not any("getNearest" in item.url.path for item in requests)
    bicycle_request = next(
        item for item in requests if item.url.path.endswith("/v3/BicycleParking")
    )
    assert bicycle_request.url.params["Lat"] == "1.29375"
    assert bicycle_request.url.params["Long"] == "103.85718"
    assert float(bicycle_request.url.params["Dist"]) == 0.8
