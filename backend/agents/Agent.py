"""Orchestrate OpenAI Decisions classification and dataset lookup with LangGraph."""

# ruff: noqa: N999 - retain the requested Agent.py module name.

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Literal, TypedDict, cast

import httpx
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from backend.agents.config.dataset_search import (
    KEYWORD_FALLBACK_MESSAGE,
    MAX_QUERY_LENGTH,
    OUT_OF_SCOPE_MESSAGE,
    UNAVAILABLE_MESSAGE,
    UNSUPPORTED_SOURCE_MESSAGE,
)
from backend.agents.contracts import DatasetClassification
from backend.agents.decisions_client import DatasetDecisionsClient
from backend.agents.tools.dataset_lookup import DatasetLookupTool
from backend.conf.settings import Settings
from backend.features.datasets.models import DatasetSearchResponse

if TYPE_CHECKING:
    from backend.features.datasets.service import DatasetService

logger = logging.getLogger(__name__)

_END_NODE = cast(Literal["__end__"], END)


class _SearchState(TypedDict, total=False):
    query: str
    page: int
    decision: DatasetClassification | None
    response: DatasetSearchResponse


class DatasetOrchestrator:
    """Run bounded intent classification and dataset lookup."""

    def __init__(
        self, datasets: DatasetService, client: httpx.AsyncClient, settings: Settings
    ) -> None:
        """Compile the graph once for the lifespan of the service.

        Args:
            datasets: Data.gov.sg dataset service used by the lookup tool.
            client: Lifespan-owned HTTP client used for model requests.
            settings: OpenAI Decisions configuration.

        Returns:
            None.

        Examples:
            >>> orchestrator = DatasetOrchestrator(datasets, client, settings)  # doctest: +SKIP
        """
        self._model = DatasetDecisionsClient(client, settings)
        self._lookup_tool = DatasetLookupTool(datasets)
        graph = StateGraph(_SearchState)
        graph.add_node("gate", self._gate)
        graph.add_node("classify", self._classify)
        graph.add_node("lookup", self._lookup)
        graph.add_edge(START, "gate")
        graph.add_conditional_edges("gate", _after_gate)
        graph.add_conditional_edges("classify", _after_classification)
        graph.add_edge("lookup", END)
        self._graph = graph.compile()

    async def search(
        self, query: str, *, page: int = 1, client_key: str = ""
    ) -> DatasetSearchResponse:
        """Find catalog metadata for an assisted dataset request.

        Args:
            query: User-entered natural-language search.
            page: Catalog page to return after classification.
            client_key: Reserved caller identifier; the budget is process wide
                and does not retain client identifiers.

        Returns:
            Catalog metadata or a terminal response without model-provided text.

        Examples:
            >>> result = await orchestrator.search("Map Singapore parks")  # doctest: +SKIP
        """
        try:
            # Do not let ambient LangSmith tracing export search terms or state.
            with tracing_context(enabled=False):
                result = await self._graph.ainvoke({"query": query, "page": page})
            return result.get("response") or _unavailable()
        except Exception:  # noqa: BLE001 - assisted search must degrade on graph failure
            logger.warning("Dataset assistant workflow failed")
            return _unavailable()

    def _gate(self, state: _SearchState) -> _SearchState:
        query = state["query"].strip()
        if not 2 <= len(query) <= MAX_QUERY_LENGTH or not query.isprintable():
            return {"response": _out_of_scope()}
        return {"query": query}

    async def _classify(self, state: _SearchState) -> _SearchState:
        decision = await self._model.classify(state["query"])
        if decision is None:
            return {"decision": None}
        if decision.scope == "out_of_scope":
            return {"response": _out_of_scope()}
        if decision.scope == "unsupported_source":
            return {"response": _unsupported()}
        return {"decision": decision}

    async def _lookup(self, state: _SearchState) -> _SearchState:
        """Use only the original query and a validated view hint for lookup."""
        decision = state["decision"]
        response = await self._lookup_tool.lookup(
            state["query"],
            page=state["page"],
            view=decision.view if decision is not None else None,
        )
        if decision is None:
            response.message = KEYWORD_FALLBACK_MESSAGE
        return {"response": response}


def _after_gate(state: _SearchState) -> Literal["classify", "__end__"]:
    return _END_NODE if "response" in state else "classify"


def _after_classification(state: _SearchState) -> Literal["lookup", "__end__"]:
    return _END_NODE if "response" in state else "lookup"


def _out_of_scope() -> DatasetSearchResponse:
    return DatasetSearchResponse(status="out_of_scope", message=OUT_OF_SCOPE_MESSAGE)


def _unsupported() -> DatasetSearchResponse:
    return DatasetSearchResponse(
        status="unsupported_source", message=UNSUPPORTED_SOURCE_MESSAGE
    )


def _unavailable() -> DatasetSearchResponse:
    return DatasetSearchResponse(
        status="assistant_unavailable", message=UNAVAILABLE_MESSAGE
    )
