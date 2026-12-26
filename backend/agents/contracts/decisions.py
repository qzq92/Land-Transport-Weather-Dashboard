"""Pydantic request and response contracts for the OpenAI Decisions API."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.features.datasets.models import DatasetView


class DatasetClassification(BaseModel):
    """Represent the validated scope and visualization classification.

    Examples:
        >>> DatasetClassification(scope="dataset_search", view="map").scope
        'dataset_search'
    """

    model_config = ConfigDict(extra="forbid", strict=True)

    scope: Literal["dataset_search", "out_of_scope", "unsupported_source"]
    view: DatasetView | None


class _DecisionChoice(BaseModel):
    """Validate one choice option in an OpenAI Decisions question."""

    model_config = ConfigDict(extra="forbid", strict=True)

    value: str
    description: str


class _DecisionQuestion(BaseModel):
    """Validate one named Choice question sent to OpenAI."""

    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["choice"]
    name: Literal["scope", "view"]
    instructions: str
    choices: list[_DecisionChoice] = Field(min_length=2, max_length=255)


class _DecisionRequest(BaseModel):
    """Validate the structured request sent to the Decisions API."""

    model_config = ConfigDict(extra="forbid", strict=True)

    model: str
    input: str
    questions: list[_DecisionQuestion] = Field(min_length=1, max_length=400)


class _DecisionProbability(BaseModel):
    """Validate one option probability returned by a Decisions choice."""

    model_config = ConfigDict(extra="forbid")

    value: str
    probability: float = Field(ge=0, le=1)


class _DecisionChoiceAnswer(BaseModel):
    """Validate one named Choice answer from OpenAI."""

    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["choice"]
    name: Literal["scope", "view"]
    choice: str
    confidence: float = Field(ge=0, le=1)
    probabilities: list[_DecisionProbability]


class _DecisionRefusal(BaseModel):
    """Represent a refused answer so the caller can fail closed."""

    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["refusal"]
    name: Literal["scope", "view"] | None


_DecisionAnswer = Annotated[
    _DecisionChoiceAnswer | _DecisionRefusal, Field(discriminator="type")
]


class _OpenAIDecisionResponse(BaseModel):
    """Read the answer array from an OpenAI Decisions response."""

    model_config = ConfigDict(extra="ignore")

    answers: list[_DecisionAnswer] = Field(min_length=2, max_length=2)
