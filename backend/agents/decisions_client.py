"""Use one bounded OpenAI Decisions request to classify search intent."""

import asyncio
from collections import deque
from threading import Lock
from time import monotonic

import httpx

from backend.agents.config.dataset_search import (
    MAX_DECISION_RESPONSE_BYTES,
    MODEL_TIMEOUT_SECONDS,
    OPENAI_DECISIONS_URL,
    RATE_WINDOW_SECONDS,
)
from backend.agents.contracts import DatasetClassification
from backend.agents.contracts.decisions import (
    _DecisionChoiceAnswer,
    _DecisionQuestion,
    _DecisionRequest,
    _OpenAIDecisionResponse,
)
from backend.agents.prompts.system_prompt import DATASET_SEARCH_QUESTIONS
from backend.conf.settings import Settings

_MODEL_TIMEOUT_SECONDS = MODEL_TIMEOUT_SECONDS

class _ModelCallBudget:
    """Track only timestamps of calls made in the current rolling window."""

    def __init__(self) -> None:
        self._calls: deque[float] = deque()
        self._lock = Lock()

    def claim(self, limit: int) -> bool:
        """Atomically reserve one call before any network I/O starts."""
        with self._lock:
            now = monotonic()
            while self._calls and now - self._calls[0] >= RATE_WINDOW_SECONDS:
                self._calls.popleft()
            if len(self._calls) >= limit:
                return False
            self._calls.append(now)
            return True


_MODEL_CALLS = _ModelCallBudget()


def _claim_model_call(limit: int) -> bool:
    """Reserve one shared hosted-model request within the rolling budget.

    Returns:
        Whether another request may be made in the current rate window.
    """
    return _MODEL_CALLS.claim(limit)


class DatasetDecisionsClient:
    """Classify search intent with one bounded OpenAI Decisions request."""

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        """Use the lifespan-owned client and validated application settings.

        Args:
            client: Shared HTTP client.
            settings: OpenAI configuration and the process-wide model call budget.

        Returns:
            None.

        Examples:
            >>> model = DatasetDecisionsClient(client, settings)  # doctest: +SKIP
        """
        self._client = client
        self._settings = settings

    async def classify(self, query: str) -> DatasetClassification | None:
        """Classify one request when the feature and process budget allow it.

        Args:
            query: Original user request, passed as shared decision input.

        Returns:
            A validated decision, or None when classification is unavailable.

        Examples:
            >>> decision = await model.classify("Map Singapore parks")  # doctest: +SKIP
        """
        settings = self._settings
        if not settings.assistant_enabled or settings.openai_api_key is None:
            return None
        if not _claim_model_call(settings.rate_limit_per_minute):
            return None

        try:
            timeout = min(settings.http_timeout_seconds, _MODEL_TIMEOUT_SECONDS)
            async with asyncio.timeout(timeout):
                return await self._request_decision(query, timeout)
        except (httpx.HTTPError, TimeoutError, TypeError, ValueError):
            return None

    async def _request_decision(
        self, query: str, timeout: float
    ) -> DatasetClassification:
        """Send named Choice questions and validate all returned answers.

        Args:
            query: Original user request evaluated by the Decisions API.
            timeout: Maximum duration allowed for the HTTP request.

        Returns:
            Validated scope and view decisions.

        Raises:
            httpx.HTTPError: If OpenAI returns an unsuccessful HTTP status.
            ValueError: If the response is oversized or violates its contract.
        """
        settings = self._settings
        api_key = settings.openai_api_key
        if api_key is None:
            raise ValueError("OpenAI API key is not configured")
        headers = {
            "Accept-Encoding": "identity",
            "Authorization": f"Bearer {api_key.get_secret_value().strip()}",
        }
        request = _DecisionRequest(
            model=settings.decision_model,
            input=query,
            questions=[
                _DecisionQuestion.model_validate(question)
                for question in DATASET_SEARCH_QUESTIONS
            ],
        )

        async with self._client.stream(
            "POST",
            OPENAI_DECISIONS_URL,
            auth=None,
            follow_redirects=False,
            timeout=timeout,
            headers=headers,
            json=request.model_dump(mode="json"),
        ) as response:
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes():
                if len(data) + len(chunk) > MAX_DECISION_RESPONSE_BYTES:
                    raise ValueError("Decisions response exceeded its byte limit")
                data.extend(chunk)
            completion = _OpenAIDecisionResponse.model_validate_json(data)

        answer_by_name: dict[str, _DecisionChoiceAnswer] = {}
        for answer in completion.answers:
            if not isinstance(answer, _DecisionChoiceAnswer):
                raise TypeError("OpenAI refused a required classification question")
            if answer.name in answer_by_name:
                raise ValueError("OpenAI returned a duplicate classification answer")
            answer_by_name[answer.name] = answer
        if set(answer_by_name) != {"scope", "view"}:
            raise ValueError("OpenAI returned an incomplete classification")

        return DatasetClassification.model_validate(
            {
                "scope": answer_by_name["scope"].choice,
                "view": (
                    None
                    if answer_by_name["view"].choice == "not_requested"
                    else answer_by_name["view"].choice
                ),
            }
        )
