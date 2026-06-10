"""Pydantic schemas for request/response validation."""

from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field


# ── Session ──────────────────────────────────────────────────────────

class SessionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    pipeline_type: str = Field(..., pattern=r"^(airflow|dbt|spark|kafka|flink|dagster|custom_etl)$")
    description: Optional[str] = ""


class SessionResponse(BaseModel):
    id: int
    name: str
    pipeline_type: str
    description: str
    status: str
    created_at: datetime
    updated_at: datetime
    artifact_count: int = 0
    finding_count: int = 0

    class Config:
        from_attributes = True


class SessionListResponse(BaseModel):
    sessions: List[SessionResponse]


# ── Artifact ─────────────────────────────────────────────────────────

class ArtifactCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    file_type: str = Field(..., pattern=r"^(log|schema|trace|dataset)$")
    content: str = Field(..., min_length=1)


class ArtifactResponse(BaseModel):
    id: int
    session_id: int
    name: str
    file_type: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


# ── Investigation Step ──────────────────────────────────────────────

class InvestigationStepResponse(BaseModel):
    id: int
    session_id: int
    step_type: str
    content: Any  # JSON-deserialised dict
    step_number: int
    created_at: datetime

    class Config:
        from_attributes = True


# ── SSE Event ───────────────────────────────────────────────────────

class InvestigationStreamEvent(BaseModel):
    event: str  # step | error | done
    step_type: Optional[str] = None
    step_number: Optional[int] = None
    content: Any = None
    message: Optional[str] = None


# ── Finding ─────────────────────────────────────────────────────────

class FindingResponse(BaseModel):
    id: int
    session_id: int
    finding_type: str
    title: str
    content: Any
    confidence_score: float
    created_at: datetime

    class Config:
        from_attributes = True


# ── Report ──────────────────────────────────────────────────────────

class ReportResponse(BaseModel):
    session_id: int
    session_name: str
    pipeline_type: str
    report_markdown: str


# ── Investigation Start ─────────────────────────────────────────────
class InvestigationStartResponse(BaseModel):
    status: str
    session_id: int