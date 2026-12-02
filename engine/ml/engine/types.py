"""
CityFlow AI 엔진 공통 타입 상수 및 검증 유틸.

BE1 Pydantic 모델과 독립적으로 동작한다.
엔진 내부에서는 plain dict를 사용하고 이 모듈의 상수로 값을 검증한다.
"""

from __future__ import annotations

# --- 비용 근거 구분 ---
BASIS_ACTUAL = "actual"          # 실측 데이터
BASIS_ESTIMATED = "estimated"    # 근거 있는 추정 (단가 × 면적 등)
BASIS_MOCK = "mock"              # 시연용 합성 데이터
BASIS_UNKNOWN = "unknown"        # 미확인
BASIS_INPUT = "input"            # 사용자 입력
BASIS_PUBLISHED = "published"    # 발표치 (도로교통공단 등)
BASIS_CALCULATED = "calculated"  # 계산값
BASIS_ASSUMED = "assumed"        # 예시 기본값

VALID_BASIS = {
    BASIS_ACTUAL, BASIS_ESTIMATED, BASIS_MOCK, BASIS_UNKNOWN,
    BASIS_INPUT, BASIS_PUBLISHED, BASIS_CALCULATED, BASIS_ASSUMED,
}

# --- 점수 산출 방식 ---
METHOD_MODEL = "model"
METHOD_RULE = "rule"

# --- 비교 기준선 ---
BASELINE_RECEIPT_ORDER = "receipt_order"    # 접수 순서 (기본)
BASELINE_COUNT_ORDER = "count_order"        # 발생 건수 순서
BASELINE_RISK_ORDER = "risk_order"          # 위험도 순서

DEFAULT_BASELINES = [
    BASELINE_RECEIPT_ORDER,
    BASELINE_COUNT_ORDER,
    BASELINE_RISK_ORDER,
]

# --- 최적화 상태 ---
STATUS_OPTIMAL = "optimal"
STATUS_FEASIBLE = "feasible"
STATUS_INFEASIBLE = "infeasible"
STATUS_UNKNOWN = "unknown"
STATUS_NO_CANDIDATES = "no_candidates"

# --- 보고서 종류 ---
REPORT_CANDIDATE_ASSESSMENT = "candidate_assessment"
REPORT_BUDGET_SUMMARY = "budget_summary"

# --- 위험 등급 ---
RISK_CRITICAL = "critical"
RISK_HIGH = "high"
RISK_MODERATE = "moderate"
RISK_LOW = "low"
RISK_INSUFFICIENT_DATA = "insufficient_data"

RISK_LEVEL_THRESHOLDS = {
    RISK_CRITICAL: 0.8,
    RISK_HIGH: 0.6,
    RISK_MODERATE: 0.3,
}

# --- 보류 사유 ---
HOLD_INPUT_NEEDED = "input_needed"
HOLD_COST_INVALID = "cost_invalid"
HOLD_EXCLUDED = "excluded"
HOLD_BENEFIT_UNKNOWN = "benefit_unknown"

# --- 분야 ---
SECTOR_SAFETY = "safety"
SECTOR_ROAD = "road"


class EngineError(Exception):
    """엔진 내부 오류. BE1은 이를 잡아서 HTTP 500으로 변환한다."""


class ValidationError(Exception):
    """입력 검증 실패. BE1은 이를 잡아서 HTTP 400/422로 변환한다."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


def validate_budget(budget_won: int) -> None:
    if type(budget_won) is not int or budget_won < 1:
        raise ValidationError("budget_won은 1 이상 정수여야 한다", "budget_won")


def validate_weights(weights: dict[str, float]) -> None:
    if not isinstance(weights, dict):
        raise ValidationError("weights는 객체여야 한다", "weights")
    for key in ("safety", "road"):
        if key not in weights:
            raise ValidationError(f"weights.{key} 필수", f"weights.{key}")
    if weights.get("safety", 0) == 0 and weights.get("road", 0) == 0:
        raise ValidationError(
            "safety와 road가 동시에 0이면 목적함수가 없다", "weights"
        )
    for key in ("safety", "road", "equity"):
        val = weights.get(key, 0)
        if type(val) not in (int, float) or not 0 <= val <= 1:
            raise ValidationError(
                f"weights.{key}는 0~1 범위여야 한다", f"weights.{key}"
            )
