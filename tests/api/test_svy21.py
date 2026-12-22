"""Tests for converting SVY21 grid coordinates to map coordinates."""

import math

from backend.features.land_transport.road.svy21 import (
    FALSE_EASTING,
    FALSE_NORTHING,
    svy21_to_wgs84,
)


def test_svy21_origin_converts_to_the_projection_origin() -> None:
    assert svy21_to_wgs84(FALSE_EASTING, FALSE_NORTHING) == (
        1.3666667,
        103.8333333,
    )


def test_svy21_conversion_preserves_east_and_north_directions() -> None:
    origin = svy21_to_wgs84(FALSE_EASTING, FALSE_NORTHING)
    northeast = svy21_to_wgs84(
        FALSE_EASTING + 1_000,
        FALSE_NORTHING + 1_000,
    )

    assert origin is not None
    assert northeast is not None
    assert northeast[0] > origin[0]
    assert northeast[1] > origin[1]


def test_svy21_conversion_rejects_non_finite_or_out_of_region_points() -> None:
    assert svy21_to_wgs84(math.nan, FALSE_NORTHING) is None
    assert svy21_to_wgs84(1_000_000, 1_000_000) is None
