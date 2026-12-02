from __future__ import annotations
from datetime import datetime

from pydantic import BaseModel

from app.models.common import DataMeta, DataSource


class EvaluationReport(BaseModel):
    evaluation_id: str
    analysis_id: str
    complaint_id: str
    complaint_summary: dict
    damage_assessment: dict
    risk_assessment: dict
    accident_history: dict | None = None
    vulnerable_exposure: dict | None = None
    unresolved_duration: dict | None = None
    factor_details: list[dict]
    missing_data: list[str]
    recommendations: list[str]
    ai_generated: bool = False
    fallback_used: bool = False
    fallback_reason: str | None = None
    created_at: datetime
    data_meta: DataMeta


class ComprehensiveReportRequest(BaseModel):
    plan_id: str
    analysis_id: str


class ComprehensiveReport(BaseModel):
    report_id: str
    analysis_id: str
    plan_id: str
    title: str
    purpose: str
    reference_date: datetime
    budget: int
    budget_source: DataSource = DataSource.MOCK
    selected_summary: dict
    unselected_summary: dict
    cost_summary: dict
    comparison_summary: dict
    data_sources: list[dict]
    limitations: list[str]
    reviewer_notes: list[str]
    ai_generated: bool = False
    fallback_used: bool = False
    fallback_reason: str | None = None
    created_at: datetime
    data_meta: DataMeta
