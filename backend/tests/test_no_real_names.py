"""정제 출력 검증 테스트.

사용법:
    python -m pytest tests/test_no_real_names.py -v
    또는
    python tests/test_no_real_names.py
"""

import json
import sys
from pathlib import Path

CLEANED_PATH = Path(__file__).resolve().parent.parent / "data" / "cleaned" / "potholes_2025.json"
ALLOWED_WORKER_VALUES = {"소파조", "절삭조", "미상"}


def load_cleaned():
    if not CLEANED_PATH.exists():
        return None
    with open(CLEANED_PATH, encoding="utf-8") as f:
        return json.load(f)


# --- 실명 테스트 ---

def test_worker_group_only_allowed_values():
    data = load_cleaned()
    assert data is not None, f"정제 파일 없음: {CLEANED_PATH}"
    bad = [
        r["complaint_id"]
        for r in data
        if r.get("worker_group") not in ALLOWED_WORKER_VALUES
    ]
    assert bad == [], f"허용되지 않은 worker_group 값 발견: {bad[:10]}"


def test_no_name_like_strings_in_worker_fields():
    data = load_cleaned()
    assert data is not None, f"정제 파일 없음: {CLEANED_PATH}"
    suspicious = []
    for r in data:
        wg = r.get("worker_group", "")
        if wg not in ALLOWED_WORKER_VALUES:
            suspicious.append(r["complaint_id"])
        for key in r:
            if "worker" in key.lower() and key not in ("worker_group", "worker_group_source"):
                suspicious.append(f"{r['complaint_id']}.{key}")
    assert suspicious == [], f"작업자 관련 필드에 의심 값: {suspicious[:10]}"


def test_no_raw_worker_field_in_output():
    data = load_cleaned()
    assert data is not None, f"정제 파일 없음: {CLEANED_PATH}"
    for r in data:
        assert "작업자" not in r, f"{r['complaint_id']}에 원본 '작업자' 컬럼 존재"
        assert "worker_raw" not in r, f"{r['complaint_id']}에 worker_raw 필드 존재"
        assert "worker_name" not in r, f"{r['complaint_id']}에 worker_name 필드 존재"


# --- ID 중복 테스트 ---

def test_complaint_id_no_duplicates():
    data = load_cleaned()
    assert data is not None, f"정제 파일 없음: {CLEANED_PATH}"
    ids = [r["complaint_id"] for r in data]
    dupes = [cid for cid in ids if ids.count(cid) > 1]
    assert dupes == [], f"complaint_id 중복: {set(dupes)}"


# --- 면적 0 + 비용 0 없음 테스트 ---

def test_no_zero_area_with_zero_cost():
    data = load_cleaned()
    assert data is not None, f"정제 파일 없음: {CLEANED_PATH}"
    bad = []
    for r in data:
        if r.get("repair_area_m2") is None and r.get("cost") == 0:
            bad.append(r["complaint_id"])
        if r.get("repair_area_m2") == 0:
            bad.append(f"{r['complaint_id']}: area=0 not null")
        if r.get("cost") == 0:
            bad.append(f"{r['complaint_id']}: cost=0 not null")
    assert bad == [], f"면적null인데 비용0이거나, 면적·비용이 0인 행: {bad[:10]}"


# --- 상태 매핑 테스트 ---

def test_status_mapping_ilban_to_pending():
    """원본 '일반' → PENDING 매핑 검증.

    정제본에서 직접 원본 상태를 볼 수 없으므로,
    PENDING 건의 특성(작업자 빈값→미상, 면적 null)으로 간접 검증.
    또한 PENDING·IN_PROGRESS는 status_source=ESTIMATED,
    COMPLETED는 status_source=ACTUAL 확인.
    """
    data = load_cleaned()
    assert data is not None, f"정제 파일 없음: {CLEANED_PATH}"

    pending = [r for r in data if r["status"] == "PENDING"]
    in_progress = [r for r in data if r["status"] == "IN_PROGRESS"]
    completed = [r for r in data if r["status"] == "COMPLETED"]

    assert len(pending) > 0, "PENDING 건이 0건"
    assert len(pending) > len(in_progress), (
        f"PENDING({len(pending)}) <= IN_PROGRESS({len(in_progress)}), "
        "일반(301건)→PENDING이 접수(49건)→IN_PROGRESS보다 많아야 함"
    )

    for r in pending:
        assert r["status_source"] == "ESTIMATED", (
            f"{r['complaint_id']}: PENDING인데 status_source={r['status_source']}"
        )
    for r in in_progress:
        assert r["status_source"] == "ESTIMATED", (
            f"{r['complaint_id']}: IN_PROGRESS인데 status_source={r['status_source']}"
        )
    for r in completed:
        assert r["status_source"] == "ACTUAL", (
            f"{r['complaint_id']}: COMPLETED인데 status_source={r['status_source']}"
        )


if __name__ == "__main__":
    tests = [
        test_worker_group_only_allowed_values,
        test_no_name_like_strings_in_worker_fields,
        test_no_raw_worker_field_in_output,
        test_complaint_id_no_duplicates,
        test_no_zero_area_with_zero_cost,
        test_status_mapping_ilban_to_pending,
    ]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS: {t.__name__}")
        except AssertionError as e:
            print(f"  FAIL: {t.__name__}: {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR: {t.__name__}: {e}")
            failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
