from __future__ import annotations
from datetime import datetime, timezone

from fastapi import APIRouter

from app.models.common import DataMeta, DataSource
from app.services import mock_data

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def get_dashboard_summary():
    summary = mock_data.get_dashboard_summary()
    now = datetime.now(timezone.utc)
    _cleaned = mock_data.is_using_cleaned()
    input_src = DataSource.ACTUAL if _cleaned else DataSource.MOCK
    return {
        **summary,
        "data_meta": DataMeta(
            data_source=input_src,
            input_source=input_src,
            result_source=DataSource.MOCK,
            updated_at=now,
            is_simulation=not _cleaned,
        ).model_dump(),
    }
