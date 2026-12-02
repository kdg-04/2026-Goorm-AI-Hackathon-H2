from __future__ import annotations
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.common import DataMeta, DataSource, RiskLevel


class RiskFactor(BaseModel):
    factor_name: str
    value: float | str | None = None
    weight: float | None = None
    description: str | None = None
    data_source: DataSource = DataSource.MOCK


class AnalysisRequest(BaseModel):
    complaint_id: str


class AnalysisResult(BaseModel):
    analysis_id: str
    complaint_id: str
    risk_score: float = Field(..., ge=0, le=100)
    risk_score_source: DataSource = DataSource.MOCK
    risk_level: RiskLevel
    risk_level_source: DataSource = DataSource.MOCK
    risk_factors: list[RiskFactor] = Field(default_factory=list)
    data_snapshot_time: datetime
    rule_version: str = "v1.0-mock"
    expired: bool = False
    expired_reason: str | None = None
    ai_generated: bool = False
    created_at: datetime
    data_meta: DataMeta
