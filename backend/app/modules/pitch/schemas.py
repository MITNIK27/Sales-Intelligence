import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.draft.models import DRAFT_TYPES


class PitchChainBuildRequest(BaseModel):
    contact_id: uuid.UUID
    product_id: uuid.UUID
    draft_type: str
    # The opportunity (business area) the pitch is for: its Brief findings and fit are used.
    opportunity_id: uuid.UUID | None = None

    @field_validator("draft_type")
    @classmethod
    def validate_draft_type(cls, v: str) -> str:
        if v not in DRAFT_TYPES:
            raise ValueError(f"draft_type must be one of {DRAFT_TYPES}")
        return v


class PitchChainSwapRequest(BaseModel):
    """Use one of a link's stored alternatives (0 is the first one listed)."""

    link: Literal["signal", "proof"]
    index: int = Field(ge=0, le=10)


class PitchChainAskRequest(BaseModel):
    text: str = Field(min_length=3, max_length=300)


class PitchChainApproveRequest(BaseModel):
    # Approve although checks failed (for example, write without proof). The email then says so.
    accept_gaps: bool = False


class PitchChainOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    contact_id: uuid.UUID
    product_id: uuid.UUID
    company_opportunity_id: uuid.UUID | None
    draft_type: str
    status: str
    links: dict[str, Any]
    checks: list[str]
    created_by_user_id: uuid.UUID | None
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    model_used: str
    prompt_version: str | None
    created_at: datetime
    updated_at: datetime
