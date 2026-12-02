"""대구 포트홀 원본 CSV → 정제 JSON 변환 스크립트.

사용법:
    python data/scripts/clean_potholes.py

입력: data/raw/대구_포트홀_2025_원본.csv
출력: data/cleaned/potholes_2025.json
"""

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
RAW_PATH = BASE_DIR / "data" / "raw" / "대구_포트홀_2025_원본.csv"
OUT_PATH = BASE_DIR / "data" / "cleaned" / "potholes_2025.json"
META_PATH = BASE_DIR / "data" / "cleaned" / "metadata.json"

STATUS_MAP = {
    "완료": "COMPLETED",
    "접수": "IN_PROGRESS",
    "일반": "PENDING",
}

KNOWN_REAL_NAMES: set[str] = set()


def classify_worker(raw: str) -> str:
    if not raw or not raw.strip():
        return "미상"
    w = raw.strip()
    if "소파" in w:
        return "소파조"
    if "절삭" in w:
        return "절삭조"
    return "미상"


def has_real_name(raw: str) -> bool:
    if not raw or not raw.strip():
        return False
    w = raw.strip()
    if "소파" in w or "절삭" in w:
        return False
    if w == "미상":
        return False
    return True


def parse_area(val: str) -> tuple[float | None, str | None, str | None]:
    try:
        area = float(val)
    except (ValueError, TypeError):
        return None, "UNKNOWN", "값 파싱 실패"
    if area == 0:
        return None, "UNKNOWN", None
    if area > 0:
        return area, "ACTUAL", None
    return None, "UNKNOWN", "음수 값"


def area_zero_reason(status_raw: str) -> str:
    if status_raw == "일반":
        return "NOT_STARTED"
    return "AREA_MISSING"


def clean(rows: list[dict]) -> tuple[list[dict], dict]:
    stats = {
        "input_rows": len(rows),
        "duplicate_removed": 0,
        "output_rows": 0,
        "real_name_blocked": 0,
        "status_unknown": 0,
        "incomplete_completed_at_nulled": 0,
        "area_zero_null": 0,
        "missing": {},
    }

    seen = set()
    deduped = []
    for row in rows:
        key = tuple(row[c] for c in row)
        if key in seen:
            stats["duplicate_removed"] += 1
            continue
        seen.add(key)
        deduped.append(row)

    deduped.sort(key=lambda r: (r["접수일자"], rows.index(r)))

    results = []
    for seq, row in enumerate(deduped, start=1):
        complaint_id = f"C-{seq:04d}"

        status_raw = row["상태"].strip()
        status = STATUS_MAP.get(status_raw)
        if status is None:
            status = "PENDING"
            status_source = "UNKNOWN"
            stats["status_unknown"] += 1
        elif status_raw == "완료":
            status_source = "ACTUAL"
        else:
            status_source = "ESTIMATED"

        received_at = row["접수일자"].strip() or None

        completed_at = None
        completed_at_raw = row["완료일자"].strip() or None
        if status == "COMPLETED" and completed_at_raw:
            completed_at = completed_at_raw
        elif status != "COMPLETED" and completed_at_raw:
            stats["incomplete_completed_at_nulled"] += 1

        damage_type = "POTHOLE"
        cat = row["유형1"].strip() or None
        subcat = row["유형2"].strip() or None

        direction = row["방향"].strip() or None
        lane = row["차선"].strip() or None
        repair_size = row["보수규모"].strip() or None

        area_val, area_source, area_reason = parse_area(row["보수면적"])
        azr = None
        if area_val is None and row["보수면적"].strip() != "":
            try:
                if float(row["보수면적"]) == 0:
                    azr = area_zero_reason(status_raw)
                    area_reason = azr
                    stats["area_zero_null"] += 1
            except ValueError:
                pass

        worker_raw = row.get("작업자", "")
        if has_real_name(worker_raw):
            stats["real_name_blocked"] += 1
        worker_group = classify_worker(worker_raw)

        lat_str = row["위도"].strip()
        lng_str = row["경도"].strip()
        location = None
        location_source = "ACTUAL"
        location_missing_reason = None
        if lat_str and lng_str:
            try:
                lat = float(lat_str)
                lng = float(lng_str)
                location = {"lat": lat, "lng": lng}
            except ValueError:
                location_missing_reason = "좌표 파싱 실패"
                location_source = "UNKNOWN"
        else:
            location_missing_reason = "원본 좌표 없음"
            location_source = "UNKNOWN"

        record = {
            "complaint_id": complaint_id,
            "received_at": received_at,
            "completed_at": completed_at,
            "completed_at_raw": completed_at_raw,
            "damage_type": damage_type,
            "damage_type_source": "ESTIMATED",
            "damage_type_detail": {
                "category": cat,
                "subcategory": subcat,
            },
            "status": status,
            "status_source": status_source,
            "direction": direction,
            "lane": lane,
            "repair_size": repair_size,
            "repair_area_m2": area_val,
            "repair_area_m2_source": area_source,
            "area_zero_reason": azr,
            "worker_group": worker_group,
            "worker_group_source": "ACTUAL",
            "location": location,
            "location_source": location_source,
            "location_missing_reason": location_missing_reason,
            "cost": None,
            "cost_source": "UNKNOWN",
            "cost_unknown_reason": "원본에 비용 정보 없음",
            "data_source": "ACTUAL",
        }
        results.append(record)

    stats["output_rows"] = len(results)

    fields_to_check = [
        "received_at", "completed_at", "direction", "lane",
        "repair_size", "repair_area_m2", "location", "cost",
    ]
    for f in fields_to_check:
        null_count = sum(1 for r in results if r.get(f) is None)
        if null_count > 0:
            stats["missing"][f] = null_count

    return results, stats


def main():
    if not RAW_PATH.exists():
        print(f"ERROR: 원본 파일 없음: {RAW_PATH}", file=sys.stderr)
        sys.exit(1)

    with open(RAW_PATH, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    print(f"원본 행 수: {len(rows)}")

    results, stats = clean(rows)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"정제 후 행 수: {stats['output_rows']}")
    print(f"중복 제거: {stats['duplicate_removed']}건")
    print(f"실명 차단 (미상 처리): {stats['real_name_blocked']}건")
    print(f"미완료 완료일자 null 처리: {stats['incomplete_completed_at_nulled']}건")
    print(f"면적=0 null 처리: {stats['area_zero_null']}건")
    print(f"상태 매핑 불가: {stats['status_unknown']}건")
    print(f"\n컬럼별 null 수:")
    for field, count in sorted(stats["missing"].items()):
        print(f"  {field}: {count}")

    dates = sorted(r["received_at"] for r in results if r["received_at"])
    metadata = {
        "data_version": "potholes-2025-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "name": "대구 포트홀 발생 정보 2025",
            "url": "https://www.data.go.kr/data/15162652/fileData.do",
            "data_number": "15162652",
        },
        "rows_original": stats["input_rows"],
        "rows_cleaned": stats["output_rows"],
        "removed": {
            "duplicate": stats["duplicate_removed"],
        },
        "transformed": {
            "real_name_to_anonymous": stats["real_name_blocked"],
        },
        "period": {
            "first_received": dates[0] if dates else None,
            "last_received": dates[-1] if dates else None,
        },
        "script": "data/scripts/clean_potholes.py",
    }
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
    print(f"메타데이터: {META_PATH}")

    print(f"\n출력: {OUT_PATH}")
    return stats


if __name__ == "__main__":
    main()
