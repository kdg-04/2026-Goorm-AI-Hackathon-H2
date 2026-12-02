from __future__ import annotations
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.common import (
    ComplaintStatus,
    DamageType,
    DataMeta,
    DataSource,
    PageMeta,
    RiskLevel,
)


class Location(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    address: str | None = None


class ComplaintCreate(BaseModel):
    damage_type: DamageType
    description: str | None = None
    location: Location | None = None
    location_missing_reason: str | None = None
    reporter: str | None = None


class ComplaintStatusUpdate(BaseModel):
    status: ComplaintStatus


class Complaint(BaseModel):
    complaint_id: str
    repair_target_id: str | None = None
    damage_type: DamageType
    description: str | None = None
    location: Location | None = None
    location_missing_reason: str | None = None
    reporter: str | None = None
    status: ComplaintStatus = ComplaintStatus.PENDING
    risk_level: RiskLevel | None = None
    risk_level_source: DataSource | None = None
    risk_score: float | None = None
    risk_score_source: DataSource | None = None
    cost: int | None = None
    cost_source: DataSource | None = None
    cost_unknown_reason: str | None = None
    received_at: datetime
    updated_at: datetime
    data_source: DataSource = DataSource.MOCK


class ComplaintDetail(Complaint):
    related_complaint_ids: list[str] = Field(default_factory=list)
    accident_history_nearby: list[dict] | None = None
    vulnerable_facilities_nearby: list[dict] | None = None
    days_unresolved: int | None = None


class ComplaintListResponse(BaseModel):
    items: list[Complaint]
    meta: PageMeta
    data_meta: DataMeta


class GeoFeature(BaseModel):
    type: str = "Feature"
    properties: dict
    geometry: dict


class GeoJsonResponse(BaseModel):
    type: str = "FeatureCollection"
    features: list[GeoFeature]
    no_location_complaints: list[dict] = Field(default_factory=list)
    data_meta: DataMeta
