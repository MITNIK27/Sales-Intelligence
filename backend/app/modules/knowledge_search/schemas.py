import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.modules.drive.links import BUSINESS_UNITS
from app.modules.knowledge_search.models import QUESTION_CHARS


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=QUESTION_CHARS)
    # Limit the documents to these business units (plus documents with no unit). Empty: all.
    business_units: list[str] = Field(default_factory=list, max_length=len(BUSINESS_UNITS))

    @field_validator("business_units")
    @classmethod
    def _known_units(cls, units: list[str]) -> list[str]:
        unknown = [u for u in units if u not in BUSINESS_UNITS]
        if unknown:
            raise ValueError(f"unknown business unit: {', '.join(unknown)}")
        return sorted(set(units))


class FollowUpRequest(BaseModel):
    question: str = Field(min_length=1, max_length=QUESTION_CHARS)


class SourceOut(BaseModel):
    label: str
    number: int | None = None  # passages and cards: 1, 2, ...; offerings have none
    kind: str  # card | passage | offering
    title: str
    text: str
    locator: str = ""
    quote: str = ""
    document_id: str | None = None
    version: int | None = None
    product_id: str | None = None


class TurnOut(BaseModel):
    id: uuid.UUID
    position: int
    question: str
    status: str  # ok | failed
    error: str | None = None
    # The checked answer (answer, fit_offerings, proof, gaps, get_ready, market_search,
    # quick_check_focus, follow_ups, note); only "note" when it failed.
    answer: dict[str, Any]
    sources: list[SourceOut]
    created_at: datetime


class ThreadOut(BaseModel):
    id: uuid.UUID
    title: str
    business_units: list[str]
    created_at: datetime
    updated_at: datetime
    turns: list[TurnOut]
    # How many more questions the person may ask today.
    questions_left: int


class ThreadSummaryOut(BaseModel):
    id: uuid.UUID
    title: str
    business_units: list[str]
    questions: int
    created_at: datetime
    updated_at: datetime


class ThreadList(BaseModel):
    items: list[ThreadSummaryOut]
    total: int
