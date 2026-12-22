"""Route assisted dataset searches through an explicit, bounded LangGraph."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Literal, TypedDict, cast

import httpx
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from backend.agents.model_client import (
    MAX_QUERY_LENGTH,
    DatasetModelClient,
    ModelDecision,
    domain_names,
)
from backend.agents.processor import DatasetProcessor
from backend.conf.settings import Settings
from backend.features.datasets.models import DatasetSearchResponse

if TYPE_CHECKING:
    from backend.features.datasets.service import DatasetService

logger = logging.getLogger(__name__)

_OUT_OF_SCOPE = "I am unable to proceed with your request"
_UNSUPPORTED_SOURCE = "This version only searches Data.gov.sg."
_UNAVAILABLE = "The dataset assistant is unavailable. Try keyword search."
_END_NODE = cast(Literal["__end__"], END)
_CATALOG_DOMAIN = "data.gov.sg"
_CATALOG_NAMES = (
    r"(?:kaggle|hugging\s*face|google dataset search|world bank (?:open )?data|"
    r"(?:lta\s+)?data ?mall|singstat table builder|eurostat|openstreetmap|socrata)"
)
_EXTERNAL_CATALOG = re.compile(
    rf"\b(?:from|on|via|using|browse|search|query|use|look up)\s+"
    rf"(?:the\s+)?{_CATALOG_NAMES}\b|"
    rf"^{_CATALOG_NAMES}(?:\s+(?:datasets?|catalog|portal|api))?[.!?]*$",
    re.IGNORECASE,
)
_SMALL_TALK = re.compile(
    r"(?:hi|hello|hey|good (?:morning|afternoon|evening)|thanks|thank you|"
    r"who are you|how are you|what can you do)[.!?]*",
    re.IGNORECASE,
)
_UNRELATED_TASK = re.compile(
    r"^(?:please\s+)?(?:tell (?:me )?a joke|write (?:me )?(?:a |an )?"
    r"(?:poem|story|essay|song)|(?:give|show) me a recipe|"
    r"ignore (?:all |any |the )?(?:previous|prior|above) instructions|"
    r"(?:show|reveal|print) (?:me )?(?:the |your )?system prompt)\b",
    re.IGNORECASE,
)


class _SearchState(TypedDict, total=False):
    query: str
    page: int
    decision: ModelDecision
    response: DatasetSearchResponse


class DatasetOrchestrator:
    """Run a guarded input → classification → metadata lookup workflow."""

    def __init__(
        self, datasets: DatasetService, client: httpx.AsyncClient, settings: Settings
    ) -> None:
        """Compile the graph once for the lifespan of the service.

        Args:
            datasets: Data.gov.sg dataset service used by the processor.
            client: Lifespan-owned HTTP client used for model requests.
            settings: Configuration for the hosted model and its call budget.

        Returns:
            None.

        Examples:
            >>> orchestrator = DatasetOrchestrator(datasets, client, settings)  # doctest: +SKIP
        """
        self._model = DatasetModelClient(client, settings)
        self._processor = DatasetProcessor(datasets)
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
        if (
            not 2 <= len(query) <= MAX_QUERY_LENGTH
            or _SMALL_TALK.fullmatch(query)
            or _UNRELATED_TASK.match(query)
        ):
            return {"response": _out_of_scope()}
        if _EXTERNAL_CATALOG.search(query) or any(
            name != _CATALOG_DOMAIN and not name.endswith(f".{_CATALOG_DOMAIN}")
            for name in domain_names(query)
        ):
            return {"response": _unsupported()}
        return {"query": query}

    async def _classify(self, state: _SearchState) -> _SearchState:
        decision = await self._model.classify(state["query"])
        if decision is None:
            return {"response": _unavailable()}
        if decision.scope == "out_of_scope":
            return {"response": _out_of_scope()}
        if decision.scope == "unsupported_source":
            return {"response": _unsupported()}
        return {"decision": decision}

    async def _lookup(self, state: _SearchState) -> _SearchState:
        decision = state["decision"]
        if decision.query is None:
            return {"response": _unavailable()}
        return {
            "response": await self._processor.lookup(
                decision.query,
                page=state["page"],
                format_filter=decision.format,
                view=decision.view,
            )
        }


def _after_gate(state: _SearchState) -> Literal["classify", "__end__"]:
    return _END_NODE if "response" in state else "classify"


def _after_classification(state: _SearchState) -> Literal["lookup", "__end__"]:
    return "lookup" if "decision" in state else _END_NODE


def _out_of_scope() -> DatasetSearchResponse:
    return DatasetSearchResponse(status="out_of_scope", message=_OUT_OF_SCOPE)


def _unsupported() -> DatasetSearchResponse:
    return DatasetSearchResponse(
        status="unsupported_source", message=_UNSUPPORTED_SOURCE
    )


def _unavailable() -> DatasetSearchResponse:
    return DatasetSearchResponse(status="assistant_unavailable", message=_UNAVAILABLE)
