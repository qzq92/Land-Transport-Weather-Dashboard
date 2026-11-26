"""Typed contracts for payloads received from external providers."""

from typing import Any, TypedDict


class DataGovPayload(TypedDict, total=False):
    """Common envelope returned by Data.gov.sg endpoints."""

    code: int
    errorMsg: str
    data: Any


class LtaODataPayload(TypedDict, total=False):
    """Common paginated envelope returned by LTA DataMall."""

    value: list[dict[str, Any]]
    ODataCount: int


class OneMapSearchPayload(TypedDict, total=False):
    """Common envelope returned by OneMap search endpoints."""

    results: list[dict[str, Any]]
    found: int


ExternalPayload = DataGovPayload | LtaODataPayload | OneMapSearchPayload
