from __future__ import annotations

import re
from datetime import datetime
from enum import Enum

from pydantic import BaseModel


class DataSource(str, Enum):
    ACTUAL = "ACTUAL"
    ESTIMATED = "ESTIMATED"
    MOCK = "MOCK"
    UNKNOWN = "UNKNOWN"
    GENERATED = "GENERATED"


class ComplaintStatus(str, Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


ALLOWED_STATUS_TRANSITIONS: dict[ComplaintStatus, list[ComplaintStatus]] = {
    ComplaintStatus.PENDING: [ComplaintStatus.IN_PROGRESS],
    ComplaintStatus.IN_PROGRESS: [ComplaintStatus.COMPLETED],
    ComplaintStatus.COMPLETED: [],
}


class DamageType(str, Enum):
    POTHOLE = "POTHOLE"
    CRACK = "CRACK"
    SUBSIDENCE = "SUBSIDENCE"
    OTHER = "OTHER"


class RiskLevel(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


COMPLAINT_ID_PATTERN = re.compile(r"^C-\d{4,}$")
REPAIR_TARGET_ID_PATTERN = re.compile(r"^R-\d{4,}$")
ANALYSIS_ID_PATTERN = re.compile(r"^A-\d{4,}$")
PLAN_ID_PATTERN = re.compile(r"^P-\d{4,}$")
REPORT_ID_PATTERN = re.compile(r"^RPT-\d{4,}$")


class ErrorResponse(BaseModel):
    detail: str
    code: str | None = None


class PageMeta(BaseModel):
    total: int
    page: int
    size: int
    pages: int


class DataMeta(BaseModel):
    data_source: DataSource = DataSource.MOCK
    input_source: DataSource = DataSource.MOCK
    result_source: DataSource = DataSource.MOCK
    snapshot_time: datetime | None = None
    updated_at: datetime
    is_simulation: bool = True
