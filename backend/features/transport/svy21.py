"""Convert Singapore SVY21 grid coordinates to WGS84 map coordinates."""

from math import cos, isfinite, pi, sin, sqrt, tan

SEMI_MAJOR_AXIS = 6_378_137.0
INVERSE_FLATTENING = 298.257_222_101
FALSE_EASTING = 28_001.642
FALSE_NORTHING = 38_744.572
LATITUDE_OF_ORIGIN = 1.366_666_666_666_67
LONGITUDE_OF_ORIGIN = 103.833_333_333_333
SINGAPORE_LATITUDE_RANGE = (1.0, 2.0)
SINGAPORE_LONGITUDE_RANGE = (103.0, 105.0)


def svy21_to_wgs84(
    easting: float,
    northing: float,
) -> tuple[float, float] | None:
    """Convert SVY21 grid coordinates to Singapore WGS84 latitude/longitude.

    Results outside the configured Singapore coordinate bounds are rejected.

    Args:
        easting: SVY21 easting in metres.
        northing: SVY21 northing in metres.

    Returns:
        A rounded latitude/longitude pair, or ``None`` for invalid or
        out-of-region coordinates.

    Examples:
        >>> coordinates = svy21_to_wgs84(28_001.642, 38_744.572)
        >>> coordinates is not None
        True
    """
    if not isfinite(easting) or not isfinite(northing):
        return None

    flattening = 1 / INVERSE_FLATTENING
    eccentricity_squared = flattening * (2 - flattening)
    second_eccentricity_squared = eccentricity_squared / (1 - eccentricity_squared)
    origin_latitude = LATITUDE_OF_ORIGIN * pi / 180
    origin_longitude = LONGITUDE_OF_ORIGIN * pi / 180
    meridional_arc_origin = _meridional_arc(
        origin_latitude,
        eccentricity_squared,
    )
    meridional_arc = meridional_arc_origin + northing - FALSE_NORTHING

    mu = meridional_arc / (
        SEMI_MAJOR_AXIS
        * (
            1
            - eccentricity_squared / 4
            - 3 * eccentricity_squared**2 / 64
            - 5 * eccentricity_squared**3 / 256
        )
    )
    third_flattening = (1 - sqrt(1 - eccentricity_squared)) / (
        1 + sqrt(1 - eccentricity_squared)
    )
    footpoint_latitude = _footpoint_latitude(mu, third_flattening)

    sine_latitude = sin(footpoint_latitude)
    cosine_latitude = cos(footpoint_latitude)
    tangent_squared = tan(footpoint_latitude) ** 2
    curvature_prime = second_eccentricity_squared * cosine_latitude**2
    curvature = SEMI_MAJOR_AXIS / sqrt(1 - eccentricity_squared * sine_latitude**2)
    radius = (
        SEMI_MAJOR_AXIS
        * (1 - eccentricity_squared)
        / (1 - eccentricity_squared * sine_latitude**2) ** 1.5
    )
    delta_easting = (easting - FALSE_EASTING) / curvature
    delta_squared = delta_easting**2
    delta_fourth = delta_squared**2
    delta_sixth = delta_fourth * delta_squared

    latitude = footpoint_latitude - (curvature * tan(footpoint_latitude) / radius) * (
        delta_squared / 2
        - (
            5
            + 3 * tangent_squared
            + 10 * curvature_prime
            - 4 * curvature_prime**2
            - 9 * second_eccentricity_squared
        )
        * delta_fourth
        / 24
        + (
            61
            + 90 * tangent_squared
            + 298 * curvature_prime
            + 45 * tangent_squared**2
            - 252 * second_eccentricity_squared
            - 3 * curvature_prime**2
        )
        * delta_sixth
        / 720
    )
    longitude = (
        origin_longitude
        + (
            delta_easting
            - (1 + 2 * tangent_squared + curvature_prime) * delta_easting**3 / 6
            + (
                5
                - 2 * curvature_prime
                + 28 * tangent_squared
                - 3 * curvature_prime**2
                + 8 * second_eccentricity_squared
                + 24 * tangent_squared**2
            )
            * delta_easting**5
            / 120
        )
        / cosine_latitude
    )

    result = (latitude * 180 / pi, longitude * 180 / pi)
    if not _is_singapore_coordinate(*result):
        return None
    return round(result[0], 7), round(result[1], 7)


def _meridional_arc(latitude: float, eccentricity_squared: float) -> float:
    """Calculate meridional arc length from the equator.

    Args:
        latitude: Geodetic latitude in radians.
        eccentricity_squared: Ellipsoid eccentricity squared.

    Returns:
        Arc length in metres.
    """
    return SEMI_MAJOR_AXIS * (
        (
            1
            - eccentricity_squared / 4
            - 3 * eccentricity_squared**2 / 64
            - 5 * eccentricity_squared**3 / 256
        )
        * latitude
        - (
            3 * eccentricity_squared / 8
            + 3 * eccentricity_squared**2 / 32
            + 45 * eccentricity_squared**3 / 1024
        )
        * sin(2 * latitude)
        + (15 * eccentricity_squared**2 / 256 + 45 * eccentricity_squared**3 / 1024)
        * sin(4 * latitude)
        - 35 * eccentricity_squared**3 / 3072 * sin(6 * latitude)
    )


def _footpoint_latitude(mu: float, third_flattening: float) -> float:
    """Calculate the footpoint latitude for an inverse Transverse Mercator.

    Args:
        mu: Normalized meridional arc in radians.
        third_flattening: Ellipsoid third flattening.

    Returns:
        Footpoint latitude in radians.
    """
    return (
        mu
        + (3 * third_flattening / 2 - 27 * third_flattening**3 / 32) * sin(2 * mu)
        + (21 * third_flattening**2 / 16 - 55 * third_flattening**4 / 32) * sin(4 * mu)
        + 151 * third_flattening**3 / 96 * sin(6 * mu)
        + 1097 * third_flattening**4 / 512 * sin(8 * mu)
    )


def _is_singapore_coordinate(latitude: float, longitude: float) -> bool:
    """Check that coordinates fall within the configured Singapore bounds.

    Args:
        latitude: Candidate latitude in decimal degrees.
        longitude: Candidate longitude in decimal degrees.

    Returns:
        Whether both coordinates are finite and within the supported bounds.
    """
    return (
        isfinite(latitude)
        and isfinite(longitude)
        and SINGAPORE_LATITUDE_RANGE[0] <= latitude <= SINGAPORE_LATITUDE_RANGE[1]
        and SINGAPORE_LONGITUDE_RANGE[0] <= longitude <= SINGAPORE_LONGITUDE_RANGE[1]
    )
