from __future__ import annotations
from datetime import datetime, timezone
from math import ceil

from fastapi import APIRouter, HTTPException, Query

from app.models.common import (
    ALLOWED_STATUS_TRANSITIONS,
    COMPLAINT_ID_PATTERN,
    ComplaintStatus,
    DamageType,
    DataMeta,
    DataSource,
    PageMeta,
    RiskLevel,
)
from app.models.complaint import ComplaintCreate, ComplaintStatusUpdate
from app.services import mock_data

router = APIRouter(prefix="/complaints", tags=["complaints"])

DETAIL_FIELDS = (
    "related_complaint_ids",
    "accident_history_nearby",
    "vulnerable_facilities_nearby",
)


def _validate_complaint_id(complaint_id: str) -> None:
    if not COMPLAINT_ID_PATTERN.match(complaint_id):
        raise HTTPException(
            status_code=422,
            detail=f"민원 ID 형식이 올바르지 않습니다: '{complaint_id}'. 형식: C-NNNN",
        )


@router.get("")
def list_complaints(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: ComplaintStatus | None = None,
    risk_level: RiskLevel | None = None,
    damage_type: DamageType | None = None,
    sort_by: str = Query("received_at", pattern=r"^(received_at|risk_score|status)$"),
    sort_order: str = Query("desc", pattern=r"^(asc|desc)$"),
    format: str | None = Query(None, pattern=r"^(geojson)$"),
):
    items = mock_data.get_all_complaints()

    if status:
        items = [c for c in items if c["status"] == status.value]
    if risk_level:
        items = [c for c in items if c.get("risk_level") == risk_level.value]
    if damage_type:
        items = [c for c in items if c["damage_type"] == damage_type.value]

    reverse = sort_order == "desc"
    items.sort(
        key=lambda c: (c.get(sort_by) is None, c.get(sort_by, "")), reverse=reverse
    )

    now = datetime.now(timezone.utc)
    _cleaned = mock_data.is_using_cleaned()
    input_src = DataSource.ACTUAL if _cleaned else DataSource.MOCK
    data_meta = DataMeta(
        data_source=input_src,
        input_source=input_src,
        result_source=DataSource.MOCK,
        updated_at=now,
        is_simulation=not _cleaned,
    ).model_dump()

    if format == "geojson":
        return _build_geojson(items, data_meta)

    total = len(items)
    pages = max(1, ceil(total / size))
    start = (page - 1) * size
    page_items = items[start : start + size]

    list_items = []
    for c in page_items:
        item = {k: v for k, v in c.items() if k not in DETAIL_FIELDS}
        list_items.append(item)

    return {
        "items": list_items,
        "meta": PageMeta(total=total, page=page, size=size, pages=pages).model_dump(),
        "data_meta": data_meta,
    }


def _build_geojson(items: list[dict], data_meta: dict) -> dict:
    features = []
    no_location: list[dict] = []
    for c in items:
        loc = c.get("location")
        if loc is None:
            no_location.append(
                {
                    "complaint_id": c["complaint_id"],
                    "reason": c.get("location_missing_reason", "위치 정보 없음"),
                }
            )
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [loc["lng"], loc["lat"]],
                },
                "properties": {
                    "complaint_id": c["complaint_id"],
                    "repair_target_id": c.get("repair_target_id"),
                    "status": c["status"],
                    "risk_level": c.get("risk_level"),
                    "risk_level_source": c.get("risk_level_source"),
                    "risk_score": c.get("risk_score"),
                    "risk_score_source": c.get("risk_score_source"),
                    "damage_type": c["damage_type"],
                    "description": c.get("description"),
                    "address": loc.get("address"),
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "no_location_complaints": no_location,
        "data_meta": data_meta,
    }


@router.get("/{complaint_id}")
def get_complaint_detail(complaint_id: str):
    _validate_complaint_id(complaint_id)
    c = mock_data.get_complaint_by_id(complaint_id)
    if c is None:
        raise HTTPException(
            status_code=404, detail=f"민원 {complaint_id}을(를) 찾을 수 없습니다"
        )

    days = None
    if c["status"] != ComplaintStatus.COMPLETED.value and c.get("received_at"):
        received = datetime.fromisoformat(c["received_at"])
        if received.tzinfo is None:
            received = received.replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - received).days

    now = datetime.now(timezone.utc)
    _det_cleaned = mock_data.is_using_cleaned()
    det_input_src = DataSource.ACTUAL if _det_cleaned else DataSource.MOCK
    is_sim_detail = c.get("data_source") == DataSource.MOCK.value or not _det_cleaned
    return {
        **c,
        "days_unresolved": days,
        "data_meta": DataMeta(
            data_source=det_input_src,
            input_source=det_input_src,
            result_source=DataSource.MOCK,
            updated_at=now,
            is_simulation=is_sim_detail,
        ).model_dump(),
    }


@router.post("", status_code=201)
def create_complaint(body: ComplaintCreate):
    data = body.model_dump()
    if data.get("location") is None and not data.get("location_missing_reason"):
        data["location_missing_reason"] = "접수 시 위치 미입력"
    result = mock_data.add_complaint(data)
    now = datetime.now(timezone.utc)
    result["data_meta"] = DataMeta(
        data_source=DataSource.MOCK, input_source=DataSource.MOCK,
        result_source=DataSource.MOCK, updated_at=now, is_simulation=True,
    ).model_dump()
    return result


@router.patch("/{complaint_id}/status")
def update_complaint_status(complaint_id: str, body: ComplaintStatusUpdate):
    _validate_complaint_id(complaint_id)
    current = mock_data.get_complaint_by_id(complaint_id)
    if current is None:
        raise HTTPException(
            status_code=404, detail=f"민원 {complaint_id}을(를) 찾을 수 없습니다"
        )

    current_status = ComplaintStatus(current["status"])
    new_status = body.status
    allowed = ALLOWED_STATUS_TRANSITIONS.get(current_status, [])
    if new_status not in allowed:
        raise HTTPException(
            status_code=422,
            detail=(
                f"상태 전이 불가: {current_status.value} → {new_status.value}. "
                f"허용: {[s.value for s in allowed]}"
            ),
        )

    result = mock_data.update_complaint_status(complaint_id, new_status.value)
    now = datetime.now(timezone.utc)
    result["data_meta"] = DataMeta(
        data_source=DataSource.MOCK, input_source=DataSource.MOCK,
        result_source=DataSource.MOCK, updated_at=now, is_simulation=True,
    ).model_dump()
    return result
