"""Tests for speed-camera location record normalization."""

from backend.features.land_transport.road.speed_camera_locations import (
    normalize_speed_camera_records,
)


def test_normalizes_snapshot_and_provider_field_names() -> None:
    records = [
        {
            "type": " Fixed Speed Camera ",
            "location": " Test Road ",
            "latitude": 1.3,
            "longitude": 103.8,
        },
        {
            "type_of_speed_camera": "Average Speed Camera",
            "location": "Expressway",
            "location_latitude": "1.4",
            "location_longitude": "103.9",
        },
    ]

    assert normalize_speed_camera_records(records) == (
        {
            "type": "Fixed Speed Camera",
            "location": "Test Road",
            "latitude": 1.3,
            "longitude": 103.8,
        },
        {
            "type": "Average Speed Camera",
            "location": "Expressway",
            "latitude": 1.4,
            "longitude": 103.9,
        },
    )


def test_skips_malformed_and_out_of_range_records() -> None:
    records = [
        None,
        "not a record",
        {
            "type": "Fixed Speed Camera",
            "location": "Invalid latitude",
            "latitude": 91,
            "longitude": 103.8,
        },
        {
            "type": "Fixed Speed Camera",
            "location": "Invalid longitude",
            "latitude": 1.3,
            "longitude": "nan",
        },
        {
            "type": " ",
            "location": "Missing type",
            "latitude": 1.3,
            "longitude": 103.8,
        },
    ]

    assert normalize_speed_camera_records(records) == ()


def test_non_list_payload_returns_empty_tuple() -> None:
    assert normalize_speed_camera_records({"records": []}) == ()
