"""Public API contract tests."""

import pytest
from backend.conf.settings import Settings
from backend.main import create_app
from pydantic import ValidationError


def test_openapi_exposes_required_versioned_operations() -> None:
    settings = Settings(_env_file=None)
    schema = create_app(settings).openapi()
    paths = schema["paths"]
    required = {
        "/api/v1/health/live",
        "/api/v1/health/ready",
        "/api/v1/locations/search",
        "/api/v1/locations/nearby/{kind}",
        "/api/v1/weather/realtime/{metric}",
        "/api/v1/weather/radar/70km",
        "/api/v1/weather/forecasts",
        "/api/v1/weather/forecasts/{period}",
        "/api/v1/environment/indices/{metric}",
        "/api/v1/environment/clusters/{disease}",
        "/api/v1/healthcare/wait-times",
        "/api/v1/land-transport/road",
        "/api/v1/land-transport/road/{resource}",
        "/api/v1/land-transport/road/ev/chargers",
        "/api/v1/land-transport/road/speed-bands",
        "/api/v1/land-transport/transit/bus/arrivals",
        "/api/v1/land-transport/transit/bus/locations",
        "/api/v1/land-transport/transit/bus/routes",
        "/api/v1/land-transport/transit/bus/services",
        "/api/v1/land-transport/transit/bus/stops",
        "/api/v1/land-transport/transit/buses",
        "/api/v1/land-transport/transit/crowding",
        "/api/v1/land-transport/transit/crowding/forecast",
        "/api/v1/land-transport/transit/rail/banner",
        "/api/v1/land-transport/transit/rail/{resource}",
        "/api/v1/dashboard",
        "/api/v1/datasets/assistant/status",
        "/api/v1/datasets/search",
        "/api/v1/datasets/{dataset_id}/preview",
    }

    assert required <= set(paths)
    assistant_status = paths["/api/v1/datasets/assistant/status"]["get"]
    assert assistant_status["responses"]["200"]["content"]["application/json"][
        "schema"
    ] == {"$ref": "#/components/schemas/DatasetAssistantStatus"}
    assert not any(
        path.removeprefix("/api/v1/").partition("/")[0] in {"transport", "transit"}
        for path in paths
    )
    assert schema["components"]["schemas"]["ApiResponse"][
        "additionalProperties"
    ] is False
    assert schema["components"]["schemas"]["CacheMetadata"][
        "additionalProperties"
    ] is False


def test_cors_configuration_rejects_wildcards() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=["*"])
