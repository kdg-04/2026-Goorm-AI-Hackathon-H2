from __future__ import annotations
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.common import DataMeta, DataSource


class BudgetOptimizeRequest(BaseModel):
    budget: int = Field(..., gt=0, le=100_000_000_000)
    analysis_id: str | None = None
    include_safety_mandatory: bool = True
    repave_cost_per_m2_won: int | None = Field(None, gt=0)
    per_repair_cost_won: int | None = Field(None, gt=0)
    recurrence_reduction_rate: float | None = Field(None, gt=0, le=1)
    allow_assumed_flat_repair: bool = False
    weights: dict[str, float] | None = None
    must_include: list[str] | None = None
    exclude: list[str] | None = None
    assumptions: dict[str, Any] | None = None


class SelectedTarget(BaseModel):
    repair_target_id: str
    complaint_ids: list[str]
    estimated_cost: int | None = None
    cost_source: DataSource | None = None
    cost_unknown_reason: str | None = None
    risk_score: float | None = None
    risk_score_source: DataSource | None = None
    risk_score_unknown_reason: str | None = None
    reason: str
    is_safety_mandatory: bool = False


class UnselectedTarget(BaseModel):
    repair_target_id: str
    complaint_ids: list[str]
    estimated_cost: int | None = None
    cost_source: DataSource | None = None
    cost_unknown_reason: str | None = None
    risk_score: float | None = None
    risk_score_source: DataSource | None = None
    risk_score_unknown_reason: str | None = None
    reason: str


class BaselineComparison(BaseModel):
    optimized_targets_count: int
    optimized_complaints_resolved: int
    optimized_cost: int
    optimized_high_risk_resolved: int
    baseline_targets_count: int
    baseline_complaints_resolved: int
    baseline_cost: int
    baseline_high_risk_resolved: int
    baseline_assumption: str
    baseline_source: DataSource = DataSource.MOCK


class BudgetPlan(BaseModel):
    plan_id: str
    analysis_id: str
    budget: int
    total_cost: int
    remaining_budget: int
    feasible: bool | None = None
    infeasible_reason: str | None = None
    selected: list[SelectedTarget]
    unselected: list[UnselectedTarget]
    safety_mandatory_cost: int
    safety_mandatory_count: int
    baseline_comparison: BaselineComparison | None = None
    data_snapshot_time: datetime
    rule_version: str = "v1.0-mock"
    ai_generated: bool = False
    created_at: datetime
    data_meta: DataMeta
