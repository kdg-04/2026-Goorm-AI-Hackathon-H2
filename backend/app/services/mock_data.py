from __future__ import annotations
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import app.config as _cfg
from app.models.common import ComplaintStatus, DataSource, RiskLevel

logger = logging.getLogger(__name__)

_complaints: list[dict[str, Any]] | None = None
_next_seq: int = 9
_using_cleaned: bool = False


_CLEANED_DEFAULTS: dict[str, Any] = {
    "repair_target_id": None,
    "status": "PENDING",
    "related_complaint_ids": [],
}


def _load_cleaned(path: str) -> list[dict[str, Any]]:
    """BE2 정제본 JSON 로드. 필드를 그대로 패스스루하고 최소한의 기본값만 채운다."""
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    result = []
    for item in raw:
        c: dict[str, Any] = dict(item)
        for key, default in _CLEANED_DEFAULTS.items():
            if key not in c or c[key] is None:
                c[key] = default
        if c.get("repair_target_id") is None:
            c["repair_target_id"] = c.get("complaint_id", "")
        if c.get("status"):
            c["status"] = c["status"].upper()
        if "updated_at" not in c:
            c["updated_at"] = c.get("received_at")
        if "data_source" not in c:
            c["data_source"] = DataSource.ACTUAL.value
        result.append(c)
    return result


def _load_complaints() -> list[dict[str, Any]]:
    global _complaints, _using_cleaned, _next_seq
    if _complaints is None:
        cp = _cfg.COMPLAINTS_PATH
        if cp and Path(cp).is_file():
            _complaints = _load_cleaned(cp)
            _using_cleaned = True
            _next_seq = len(_complaints) + 1
            logger.info("정제본 로드: %s (%d건)", cp, len(_complaints))
        else:
            path = _cfg.MOCK_DATA_DIR / "complaints.json"
            with open(path, encoding="utf-8") as f:
                _complaints = json.load(f)
            _using_cleaned = False
    return _complaints


def is_using_cleaned() -> bool:
    _load_complaints()
    return _using_cleaned


def get_all_complaints() -> list[dict[str, Any]]:
    return list(_load_complaints())


def get_complaint_by_id(complaint_id: str) -> dict[str, Any] | None:
    for c in _load_complaints():
        if c["complaint_id"] == complaint_id:
            return dict(c)
    return None


def add_complaint(data: dict[str, Any]) -> dict[str, Any]:
    global _next_seq
    complaints = _load_complaints()
    cid = f"C-{_next_seq:04d}"
    rtid = f"R-{_next_seq:04d}"
    _next_seq += 1

    now = datetime.now(timezone.utc).isoformat()
    new: dict[str, Any] = {
        "complaint_id": cid,
        "repair_target_id": rtid,
        "damage_type": data.get("damage_type", "OTHER"),
        "description": data.get("description"),
        "location": data.get("location"),
        "location_missing_reason": data.get("location_missing_reason"),
        "reporter": data.get("reporter"),
        "status": ComplaintStatus.PENDING.value,
        "risk_level": None,
        "risk_level_source": None,
        "risk_score": None,
        "risk_score_source": None,
        "cost": None,
        "cost_source": None,
        "cost_unknown_reason": "신규 접수 — 현장 확인 전",
        "received_at": now,
        "updated_at": now,
        "data_source": DataSource.MOCK.value,
        "related_complaint_ids": [],
        "accident_history_nearby": None,
        "vulnerable_facilities_nearby": None,
    }
    complaints.append(new)
    return dict(new)


def update_complaint_status(
    complaint_id: str, new_status: str
) -> dict[str, Any] | None:
    for c in _load_complaints():
        if c["complaint_id"] == complaint_id:
            c["status"] = new_status
            c["updated_at"] = datetime.now(timezone.utc).isoformat()
            return dict(c)
    return None


def get_dashboard_summary() -> dict[str, Any]:
    complaints = _load_complaints()
    total = len(complaints)
    pending = sum(1 for c in complaints if c["status"] == ComplaintStatus.PENDING.value)
    in_progress = sum(
        1 for c in complaints if c["status"] == ComplaintStatus.IN_PROGRESS.value
    )
    completed = sum(
        1 for c in complaints if c["status"] == ComplaintStatus.COMPLETED.value
    )
    urgent = sum(
        1
        for c in complaints
        if c.get("risk_level") in (RiskLevel.CRITICAL.value, RiskLevel.HIGH.value)
        and c["status"] != ComplaintStatus.COMPLETED.value
    )
    return {
        "total": total,
        "pending": pending,
        "in_progress": in_progress,
        "completed": completed,
        "urgent_review": urgent,
    }


# --- 군집 메타데이터 로더 (data_version 추적) ---

_cluster_metadata: dict[str, Any] | None = None


def _load_cluster_metadata() -> dict[str, Any] | None:
    global _cluster_metadata
    if _cluster_metadata is not None:
        return _cluster_metadata
    if not _cfg.DATA_DIR:
        return None
    meta_path = Path(_cfg.DATA_DIR) / "ml" / "output" / "metadata.json"
    if not meta_path.is_file():
        return None
    with open(meta_path, encoding="utf-8") as f:
        _cluster_metadata = json.load(f)
    logger.info("군집 메타데이터 로드: %s (version=%s)", meta_path, _cluster_metadata.get("data_version"))
    return _cluster_metadata


def get_data_version() -> str | None:
    meta = _load_cluster_metadata()
    if meta is None:
        return None
    return meta.get("data_version")


def _load_engine_candidates() -> list[dict[str, Any]] | None:
    """ml/output/candidates.json 로드. 파일 없으면 None."""
    if not _cfg.DATA_DIR:
        return None
    cand_path = Path(_cfg.DATA_DIR) / "ml" / "output" / "candidates.json"
    if not cand_path.is_file():
        return None
    with open(cand_path, encoding="utf-8") as f:
        return json.load(f)


def _load_clusters_geojson() -> dict[str, Any] | None:
    """ml/output/clusters.geojson 로드. 파일 없으면 None."""
    if not _cfg.DATA_DIR:
        return None
    geo_path = Path(_cfg.DATA_DIR) / "ml" / "output" / "clusters.geojson"
    if not geo_path.is_file():
        return None
    with open(geo_path, encoding="utf-8") as f:
        return json.load(f)
