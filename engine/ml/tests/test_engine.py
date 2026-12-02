"""
엔진 경계 조건 테스트 — C02 작성, G02 독립 검증 대상.

BE1 API 경계 조건(입력 검증, null 처리 등)은 BE1 담당.
이 파일은 엔진 내부 경계만 테스트한다.
"""

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from ml.engine import (
    assess_risk,
    build_candidates,
    compare_baselines,
    estimate_cost,
    optimize_budget,
    generate_report,
)
from ml.engine.types import EngineError, ValidationError


# --- 테스트 데이터 ---
def _cluster(id_: str, **overrides):
    base = {
        "id": id_,
        "record_count": 5,
        "recur_count": 2,
        "early_recur_count": 1,
        "repair_area_m2": 10.0,
        "lat": 35.87,
        "lon": 128.60,
        "earliest_receipt_date": "2025-02-01",
        "complaint_ids": [],
    }
    base.update(overrides)
    return base


def _candidate(id_: str, cost: int | None = 1_000_000, benefit: int = 500_000, **kw):
    base = {
        "id": id_,
        "type": "D",
        "name": f"테스트 {id_}",
        "total_project_cost_won": cost,
        "weighted_benefit_won": benefit,
        "sector": "road",
        "risk_score": 0.5,
        "method": "rule",
        "earliest_receipt_date": "2025-02-01",
        "record_count": 5,
        "equity_index": 0.3,
    }
    base.update(kw)
    return base


# ========== assess_risk ==========

class TestAssessRisk:
    def test_empty_clusters(self):
        result = assess_risk(clusters=[], prediction_date="2025-06-30")
        assert result["items"] == []
        assert result["metadata"]["cluster_count"] == 0

    def test_rule_score_range(self):
        clusters = [
            _cluster("D-001", record_count=1, recur_count=0, early_recur_count=0),
            _cluster("D-002", record_count=20, recur_count=10, early_recur_count=8),
        ]
        result = assess_risk(clusters=clusters)
        for item in result["items"]:
            assert 0 <= item["risk_score"] <= 1

    def test_deterministic(self):
        clusters = [_cluster("D-001"), _cluster("D-002")]
        r1 = assess_risk(clusters=clusters)
        r2 = assess_risk(clusters=clusters)
        assert r1["items"] == r2["items"]

    def test_rank_ordering(self):
        clusters = [
            _cluster("D-001", record_count=1, recur_count=0, early_recur_count=0),
            _cluster("D-002", record_count=10, recur_count=5, early_recur_count=3),
        ]
        result = assess_risk(clusters=clusters)
        scores = [i["risk_score"] for i in result["items"]]
        assert scores == sorted(scores, reverse=True)

    def test_missing_area(self):
        clusters = [_cluster("D-001", repair_area_m2=None)]
        result = assess_risk(clusters=clusters)
        assert any("면적" in w for w in result["items"][0]["warnings"])

    def test_model_path_nonexistent(self):
        with pytest.raises(EngineError):
            assess_risk(clusters=[_cluster("D-001")], model_path="/nonexistent/model.pkl")

    def test_risk_level_assigned(self):
        """모든 항목에 risk_level이 할당된다."""
        clusters = [
            _cluster("D-001", record_count=1, recur_count=0, early_recur_count=0),
            _cluster("D-002", record_count=20, recur_count=10, early_recur_count=8),
        ]
        result = assess_risk(clusters=clusters)
        valid_levels = {"critical", "high", "moderate", "low", "insufficient_data"}
        for item in result["items"]:
            assert item["risk_level"] in valid_levels
            assert isinstance(item["must_include"], bool)
            assert "risk_basis" in item

    def test_risk_level_critical_must_include(self):
        """critical 등급은 must_include=True."""
        clusters = [
            _cluster("D-001", record_count=1, recur_count=0, early_recur_count=0),
            _cluster("D-002", record_count=50, recur_count=30, early_recur_count=25,
                     repair_area_m2=100.0),
        ]
        result = assess_risk(clusters=clusters)
        high_item = result["items"][0]  # 가장 높은 점수
        if high_item["risk_score"] >= 0.8:
            assert high_item["must_include"] is True
            assert high_item["must_include_reason"] is not None
            assert "단정하지 않는다" in high_item["must_include_reason"]

    def test_score_metadata(self):
        """메타데이터에 상대 점수 설명이 포함된다."""
        result = assess_risk(clusters=[_cluster("D-001")])
        meta = result["metadata"]
        assert meta["score_type"] == "relative_priority"
        assert "상대적" in meta["score_description"]
        assert meta["level_criteria_source"] == "cityflow_demo_rule"

    def test_insufficient_data_quality(self):
        """데이터 부족 시 insufficient_data로 판정."""
        clusters = [_cluster("D-001", repair_area_m2=None, recur_count=None,
                             early_recur_count=None)]
        result = assess_risk(clusters=clusters)
        item = result["items"][0]
        assert item["risk_level"] == "insufficient_data"
        assert item["needs_field_check"] is True

    def test_needs_field_check_for_high(self):
        """high 등급은 needs_field_check=True."""
        clusters = [
            _cluster("D-001", record_count=1, recur_count=0, early_recur_count=0),
            _cluster("D-002", record_count=20, recur_count=10, early_recur_count=8,
                     repair_area_m2=50.0),
        ]
        result = assess_risk(clusters=clusters)
        for item in result["items"]:
            if item["risk_level"] in ("critical", "high"):
                assert item["needs_field_check"] is True
            elif item["risk_level"] in ("moderate", "low"):
                assert item["needs_field_check"] is False

    def test_risk_level_boundaries(self):
        """경계값에서 등급이 올바르게 판정된다."""
        clusters = [
            _cluster("D-001", record_count=1, recur_count=0, early_recur_count=0, repair_area_m2=1.0),
            _cluster("D-002", record_count=5, recur_count=2, early_recur_count=1, repair_area_m2=5.0),
            _cluster("D-003", record_count=10, recur_count=5, early_recur_count=3, repair_area_m2=15.0),
            _cluster("D-004", record_count=20, recur_count=10, early_recur_count=8, repair_area_m2=50.0),
            _cluster("D-005", record_count=50, recur_count=30, early_recur_count=25, repair_area_m2=100.0),
        ]
        result = assess_risk(clusters=clusters)
        levels_found = {item["risk_level"] for item in result["items"]}
        assert len(levels_found) >= 2

    def test_model_scoring(self):
        """학습된 모델이 있으면 모델 기반 점수를 반환한다."""
        model_path = str(PROJECT_ROOT / "ml" / "models" / "recurrence_model.joblib")
        if not Path(model_path).exists():
            pytest.skip("학습된 모델 파일 없음")
        clusters = [
            _cluster("D-001", record_count=5, recur_count=2, early_recur_count=1,
                     last_completion_date="2025-05-01"),
            _cluster("D-002", record_count=20, recur_count=10, early_recur_count=8,
                     repair_area_m2=50.0, last_completion_date="2025-06-15"),
        ]
        result = assess_risk(
            clusters=clusters, model_path=model_path, prediction_date="2025-06-30"
        )
        assert result["metadata"]["method"] == "model"
        for item in result["items"]:
            assert 0 <= item["risk_score"] <= 1
            assert item["method"] == "model"
            assert item["risk_level"] in {"critical", "high", "moderate", "low", "insufficient_data"}

    def test_model_risk_basis_not_rule(self):
        """모델 모드에서 risk_basis가 '규칙 기반 가중합'이 아니어야 한다."""
        model_path = str(PROJECT_ROOT / "ml" / "models" / "recurrence_model.joblib")
        if not Path(model_path).exists():
            pytest.skip("학습된 모델 파일 없음")
        clusters = [_cluster("D-001", last_completion_date="2025-05-01")]
        result = assess_risk(clusters=clusters, model_path=model_path, prediction_date="2025-06-30")
        for item in result["items"]:
            assert item["risk_basis"] != "규칙 기반 가중합"

    def test_empty_result_has_full_metadata(self):
        """빈 클러스터도 score_type, level_criteria 등 전체 metadata를 반환한다."""
        result = assess_risk(clusters=[], prediction_date="2025-06-30")
        md = result["metadata"]
        assert md["score_type"] == "relative_priority"
        assert "level_criteria" in md
        assert "level_criteria_source" in md
        assert "level_criteria_note" in md

    def test_single_cluster_warning(self):
        """규칙 기반 모드에서 군집 1개 입력 시 경고가 발생한다."""
        result = assess_risk(clusters=[_cluster("D-001")])
        assert result["items"][0]["risk_score"] == 0.5
        warnings = result["metadata"]["warnings"]
        assert len(warnings) == 1
        assert "군집 1개" in warnings[0]

    def test_nan_risk_score_insufficient(self):
        """미산정 점수는 null이며 정상 점수보다 뒤에 정렬된다."""
        import json
        clusters = [
            _cluster("D-001", repair_area_m2=float("nan"), recur_count=None),
            _cluster("D-002", record_count=10, recur_count=5, early_recur_count=3),
        ]
        result = assess_risk(clusters=clusters)
        json.dumps(result, allow_nan=False)
        assert [item["cluster_id"] for item in result["items"]] == ["D-002", "D-001"]
        unknown = result["items"][-1]
        assert unknown["risk_score"] is None
        assert unknown["risk_level"] == "insufficient_data"
        assert unknown["needs_field_check"] is True


# ========== estimate_cost ==========

class TestEstimateCost:
    def test_basic_estimation(self):
        result = estimate_cost(
            clusters=[_cluster("D-001")],
            repave_cost_per_m2_won=45000,
        )
        item = result["items"][0]
        assert item["initial_repair_cost"]["value_won"] == 450000  # 10m² × 45000
        assert item["initial_repair_cost"]["basis"] == "input"

    def test_per_repair_priority(self):
        """per_repair_cost_won이 repave_cost_per_m2_won보다 우선."""
        result = estimate_cost(
            clusters=[_cluster("D-001")],
            repave_cost_per_m2_won=45000,
            per_repair_cost_won=200000,
        )
        item = result["items"][0]
        assert item["initial_repair_cost"]["value_won"] == 200000
        assert item["initial_repair_cost"]["basis"] == "input"

    def test_no_cost_params(self):
        """단가 미입력 시 비용 미산정."""
        result = estimate_cost(clusters=[_cluster("D-001")])
        item = result["items"][0]
        assert item["initial_repair_cost"]["value_won"] is None
        assert item["initial_repair_cost"]["basis"] == "unknown"

    def test_no_area(self):
        """면적 없으면 ㎡ 단가만으로 비용 미산정."""
        result = estimate_cost(
            clusters=[_cluster("D-001", repair_area_m2=None)],
            repave_cost_per_m2_won=45000,
        )
        item = result["items"][0]
        assert item["initial_repair_cost"]["value_won"] is None

    def test_damage_claim_without_probability(self):
        """배상 확률 미입력 시 경고."""
        result = estimate_cost(
            clusters=[_cluster("D-001")],
            repave_cost_per_m2_won=45000,
            damage_claim_probability=None,
            recurrence_reduction_rate=0.1,
        )
        item = result["items"][0]
        recur = item["annual_recurrence_cost"]
        assert recur["claim_cost_won"] is None
        assert any("배상" in w for w in item["warnings"])

    def test_negative_cost_raises(self):
        with pytest.raises(ValidationError):
            estimate_cost(
                clusters=[_cluster("D-001")],
                repave_cost_per_m2_won=-100,
            )

    def test_recur_count_none_no_crash(self):
        """recur_count=None이어도 TypeError 없이 처리된다."""
        result = estimate_cost(
            clusters=[_cluster("D-001", recur_count=None)],
            repave_cost_per_m2_won=45000,
        )
        item = result["items"][0]
        assert item["initial_repair_cost"]["value_won"] is not None

    def test_initial_vs_recurrence_separate(self):
        """초기 보수비와 재발 보수비가 분리되어 있는지."""
        result = estimate_cost(
            clusters=[_cluster("D-001", recur_count=3)],
            repave_cost_per_m2_won=45000,
            damage_claim_probability=0.02,
            recurrence_reduction_rate=0.1,
        )
        item = result["items"][0]
        init = item["initial_repair_cost"]["value_won"]
        recur = item["annual_recurrence_cost"]["value_won"]
        assert init is not None
        assert recur is not None
        assert init != recur


# ========== optimize_budget ==========

class TestOptimizeBudget:
    def test_basic_optimal(self):
        result = optimize_budget(
            candidates=[_candidate("D-001"), _candidate("D-002")],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7, "equity": 0.0},
        )
        assert result["status"] == "optimal"
        assert result["budget"]["spent_won"] <= result["budget"]["input_won"]

    def test_budget_too_small(self):
        """예산 부족 → infeasible (필수 포함 시)."""
        result = optimize_budget(
            candidates=[_candidate("D-001", cost=10_000_000)],
            budget_won=5_000_000,
            weights={"safety": 0.3, "road": 0.7},
            must_include=["D-001"],
        )
        assert result["status"] == "infeasible"

    def test_must_include_null_cost_returns_unknown(self):
        """필수 후보 비용 null → status unknown (ValidationError 아님)."""
        result = optimize_budget(
            candidates=[_candidate("D-001", cost=None)],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
            must_include=["D-001"],
        )
        assert result["status"] == "unknown"
        assert "unresolved_must_include" in result
        assert result["unresolved_must_include"][0]["candidate_id"] == "D-001"
        assert len(result["selected"]) == 0

    def test_benefit_null_held(self):
        """편익 null인 후보는 보류."""
        result = optimize_budget(
            candidates=[_candidate("D-001", cost=1_000_000, benefit=None)],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
        )
        assert len(result["held"]) == 1
        assert result["held"][0]["reason"] == "benefit_unknown"

    def test_must_include_benefit_null_reports_correct_reason(self):
        """필수 후보 편익 null → '비용 미확인'이 아닌 실제 사유를 보고한다."""
        result = optimize_budget(
            candidates=[_candidate("D-001", cost=1_000_000, benefit=None)],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
            must_include=["D-001"],
        )
        assert result["status"] == "unknown"
        reason = result["unresolved_must_include"][0]["reason"]
        assert reason == "benefit_unknown"

    def test_must_include_nonexistent_id(self):
        """존재하지 않는 필수 후보 ID가 감지된다."""
        result = optimize_budget(
            candidates=[_candidate("D-001")],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
            must_include=["D-999"],
        )
        assert result["status"] == "unknown"
        assert result["unresolved_must_include"][0]["candidate_id"] == "D-999"

    def test_no_candidates(self):
        result = optimize_budget(
            candidates=[],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
        )
        assert result["status"] == "no_candidates"

    def test_null_cost_held(self):
        """비용 null인 후보는 보류."""
        result = optimize_budget(
            candidates=[_candidate("D-001", cost=None)],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
        )
        assert len(result["held"]) == 1
        assert result["held"][0]["reason"] == "input_needed"

    def test_must_and_exclude_conflict(self):
        with pytest.raises(ValidationError):
            optimize_budget(
                candidates=[_candidate("D-001")],
                budget_won=10_000_000,
                weights={"safety": 0.3, "road": 0.7},
                must_include=["D-001"],
                exclude=["D-001"],
            )

    def test_zero_weights_raises(self):
        with pytest.raises(ValidationError):
            optimize_budget(
                candidates=[_candidate("D-001")],
                budget_won=10_000_000,
                weights={"safety": 0.0, "road": 0.0},
            )

    def test_negative_budget_raises(self):
        with pytest.raises(ValidationError):
            optimize_budget(
                candidates=[_candidate("D-001")],
                budget_won=-1,
                weights={"safety": 0.3, "road": 0.7},
            )

    def test_deterministic(self):
        cands = [_candidate("D-001"), _candidate("D-002")]
        r1 = optimize_budget(candidates=cands, budget_won=10_000_000,
                             weights={"safety": 0.3, "road": 0.7})
        r2 = optimize_budget(candidates=cands, budget_won=10_000_000,
                             weights={"safety": 0.3, "road": 0.7})
        assert [s["candidate_id"] for s in r1["selected"]] == \
               [s["candidate_id"] for s in r2["selected"]]

    def test_must_include_in_result(self):
        result = optimize_budget(
            candidates=[_candidate("D-001"), _candidate("D-002")],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
            must_include=["D-001"],
        )
        must_ids = [s["candidate_id"] for s in result["selected"] if s["must_include"]]
        assert "D-001" in must_ids

    def test_baseline_comparison_included(self):
        """include_baselines=True이면 반환값에 baseline_comparison 포함."""
        result = optimize_budget(
            candidates=[_candidate("D-001"), _candidate("D-002")],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
            include_baselines=True,
        )
        assert "baseline_comparison" in result
        bc = result["baseline_comparison"]
        assert "cityflow" in bc
        assert "baselines" in bc
        assert "receipt_order" in bc["baselines"]

    def test_baseline_comparison_excluded(self):
        """include_baselines=False이면 baseline_comparison 없음."""
        result = optimize_budget(
            candidates=[_candidate("D-001")],
            budget_won=10_000_000,
            weights={"safety": 0.3, "road": 0.7},
            include_baselines=False,
        )
        assert "baseline_comparison" not in result

    def test_baseline_same_budget_constraint(self):
        """기준선도 동일 예산 제약을 준수."""
        cands = [
            _candidate("D-001", cost=3_000_000, benefit=1_000_000),
            _candidate("D-002", cost=4_000_000, benefit=2_000_000),
            _candidate("D-003", cost=5_000_000, benefit=3_000_000),
        ]
        budget = 7_000_000
        result = optimize_budget(
            candidates=cands,
            budget_won=budget,
            weights={"safety": 0.3, "road": 0.7},
            include_baselines=True,
        )
        for bl_name, bl in result["baseline_comparison"]["baselines"].items():
            assert bl["total_cost_won"] <= budget, f"{bl_name} 예산 초과"


# ========== compare_baselines ==========

class TestCompareBaselines:
    def _make_opt_result(self, selected_ids):
        return {
            "budget": {"input_won": 10_000_000, "spent_won": 2_000_000, "remaining_won": 8_000_000},
            "selected": [{"candidate_id": cid, "benefit_won": 500_000, "must_include": False}
                         for cid in selected_ids],
            "held": [],
        }

    def test_same_candidates_same_conditions(self):
        """모든 기준선이 동일한 후보·예산·제약을 사용."""
        cands = [_candidate("D-001"), _candidate("D-002")]
        opt = self._make_opt_result(["D-001", "D-002"])
        result = compare_baselines(optimize_result=opt, candidates=cands)
        for bl in result["baselines"].values():
            assert bl["total_cost_won"] <= opt["budget"]["input_won"]

    def test_receipt_order_missing_date(self):
        """접수일 없으면 경고."""
        cands = [_candidate("D-001", earliest_receipt_date=None)]
        opt = self._make_opt_result(["D-001"])
        result = compare_baselines(optimize_result=opt, candidates=cands)
        bl = result["baselines"]["receipt_order"]
        assert any("접수일" in w for w in bl["warnings"])

    def test_comparison_note_exists(self):
        cands = [_candidate("D-001")]
        opt = self._make_opt_result(["D-001"])
        result = compare_baselines(optimize_result=opt, candidates=cands)
        assert "단정하지 않는다" in result["comparison_note"]

    def test_benefit_null_tracked(self):
        """편익 null 후보의 count가 정확하다."""
        cands = [
            _candidate("D-001", benefit=500_000),
            _candidate("D-002", benefit=None),
        ]
        opt = self._make_opt_result(["D-001", "D-002"])
        result = compare_baselines(optimize_result=opt, candidates=cands)
        for bl in result["baselines"].values():
            assert bl["benefit_known_count"] == 1
            assert bl["benefit_unknown_count"] == 1
            assert bl["total_benefit_won"] == 500_000

    def test_cityflow_benefit_tracking(self):
        """CityFlow 쪽도 편익 null을 추적한다."""
        cands = [_candidate("D-001", benefit=500_000)]
        opt = self._make_opt_result(["D-001"])
        result = compare_baselines(optimize_result=opt, candidates=cands)
        cf = result["cityflow"]
        assert cf["benefit_known_count"] == 1
        assert cf["benefit_unknown_count"] == 0

    def test_benefit_zero_vs_null_distinct(self):
        """편익 0(실제)과 null(미확인)은 구분된다."""
        cands = [
            _candidate("D-001", benefit=0),
            _candidate("D-002", benefit=None),
        ]
        opt = self._make_opt_result(["D-001", "D-002"])
        result = compare_baselines(optimize_result=opt, candidates=cands)
        bl = list(result["baselines"].values())[0]
        assert bl["benefit_known_count"] == 1
        assert bl["benefit_unknown_count"] == 1


# ========== build_candidates ==========

class TestBuildCandidates:
    def test_basic_generation(self):
        """기본 후보 생성."""
        clusters = [
            _cluster("D-001", recur_count=3),
            _cluster("D-002", recur_count=0),
        ]
        result = build_candidates(
            clusters=clusters,
            repave_cost_per_m2_won=45000,
            damage_claim_probability=0.02,
            weights={"safety": 0.3, "road": 0.7, "equity": 0.0},
        )
        assert len(result["candidates"]) == 2
        assert "risk_assessment" in result
        assert "cost_estimation" in result
        for c in result["candidates"]:
            assert "risk_level" in c
            assert "must_include" in c
            assert "benefit_detail" in c

    def test_no_cost_params_benefit_null(self):
        """비용 파라미터 없으면 편익 null."""
        clusters = [_cluster("D-001", recur_count=3)]
        result = build_candidates(
            clusters=clusters,
            weights={"safety": 0.3, "road": 0.7},
        )
        c = result["candidates"][0]
        assert c["weighted_benefit_won"] is None
        assert c["benefit_detail"]["benefit_type"] == "unavailable"

    def test_cost_change_recalculates(self):
        """단가 변경 시 편익이 재계산된다."""
        clusters = [_cluster("D-001", recur_count=3)]
        r1 = build_candidates(
            clusters=clusters,
            repave_cost_per_m2_won=45000,
            damage_claim_probability=0.02,
            recurrence_reduction_rate=0.1,
            weights={"safety": 0.3, "road": 0.7},
        )
        r2 = build_candidates(
            clusters=clusters,
            repave_cost_per_m2_won=90000,
            damage_claim_probability=0.02,
            recurrence_reduction_rate=0.1,
            weights={"safety": 0.3, "road": 0.7},
        )
        b1 = r1["candidates"][0]["weighted_benefit_won"]
        b2 = r2["candidates"][0]["weighted_benefit_won"]
        assert b1 is not None and b2 is not None and b2 > b1

    def test_complaint_ids_preserved(self):
        """complaint_ids가 보존된다."""
        clusters = [_cluster("D-001", complaint_ids=["C-0001", "C-0002"])]
        result = build_candidates(
            clusters=clusters,
            repave_cost_per_m2_won=45000,
            weights={"safety": 0.3, "road": 0.7},
        )
        assert result["candidates"][0]["complaint_ids"] == ["C-0001", "C-0002"]

    def test_zero_recurrence_no_fabricated_benefit(self):
        """재발 없으면 편익을 임의 생성하지 않는다."""
        clusters = [_cluster("D-001", recur_count=0)]
        result = build_candidates(
            clusters=clusters,
            repave_cost_per_m2_won=45000,
            damage_claim_probability=0.02,
            recurrence_reduction_rate=0.1,
            weights={"safety": 0.3, "road": 0.7},
        )
        c = result["candidates"][0]
        assert c["weighted_benefit_won"] is None
        assert "편익 계산 불가" in (c["benefit_detail"].get("reason") or "")


# ========== generate_report ==========

class TestGenerateReport:
    def test_dict_format(self):
        opt = {
            "status": "optimal",
            "budget": {"input_won": 10_000_000, "spent_won": 1_000_000, "remaining_won": 9_000_000},
            "selected": [], "held": [],
            "assumptions_used": {"analysis_years": 5, "discount_rate": 0.045, "price_base_year": 2025},
            "warnings": [],
        }
        result = generate_report(optimize_result=opt, kind="budget_summary", format="dict")
        assert result["format"] == "dict"
        assert isinstance(result["content"], dict)

    def test_html_format(self):
        opt = {
            "status": "optimal",
            "budget": {"input_won": 10_000_000, "spent_won": 1_000_000, "remaining_won": 9_000_000},
            "selected": [], "held": [],
            "assumptions_used": {"analysis_years": 5, "discount_rate": 0.045, "price_base_year": 2025},
            "warnings": [],
        }
        result = generate_report(optimize_result=opt, kind="budget_summary", format="html")
        assert result["format"] == "html"
        assert "<!DOCTYPE html>" in result["content"]

    def test_non_template_raises(self):
        opt = {"status": "optimal", "budget": {}, "selected": [], "held": [],
               "assumptions_used": {}, "warnings": []}
        with pytest.raises(EngineError):
            generate_report(optimize_result=opt, template_mode=False)
