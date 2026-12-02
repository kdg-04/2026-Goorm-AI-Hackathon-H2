from __future__ import annotations

import pytest

from ml.engine import build_candidates, optimize_budget
from ml.engine.config import get_default, get_default_weights
from ml.engine.types import ValidationError


def test_omitted_or_null_weights_use_the_same_default_without_shared_mutation():
    expected = {"safety": 0.5, "road": 0.5, "equity": 0.1}
    built = build_candidates(clusters=[])
    assert built["metadata"]["weights_used"] == expected
    assert optimize_budget(candidates=[], budget_won=1)["weights_used"] == expected
    assert optimize_budget(candidates=[], budget_won=1, weights=None)["weights_used"] == expected
    built["metadata"]["weights_used"]["road"] = 0
    get_default("weights")["equity"] = 1
    assert get_default_weights() == expected


def test_road_weight_and_equity_multiplier_preserve_the_monetary_benefit():
    candidate = {"id": "D-1", "total_project_cost_won": 50, "weighted_benefit_won": 1000,
                 "sector": "road", "equity_index": 1.0}
    default = optimize_budget(candidates=[candidate], budget_won=50)
    assert default["selected"][0]["benefit_won"] == 1000
    assert default["selected"][0]["weighted_score"] == 550

    custom = {"safety": 0.8, "road": 0.9, "equity": 0.2}
    weighted = optimize_budget(candidates=[candidate], budget_won=50, weights=custom)
    assert weighted["weights_used"] == custom
    assert weighted["selected"][0]["weighted_score"] == 1080

    no_equity = {"safety": 0.8, "road": 0.9}
    explicit = optimize_budget(candidates=[candidate], budget_won=50, weights=no_equity)
    assert explicit["weights_used"] == {**no_equity, "equity": 0}
    assert explicit["selected"][0]["weighted_score"] == 900
    assert "equity" not in no_equity


@pytest.mark.parametrize("invalid", [{}, {"safety": 0, "road": 0}, {"safety": 0.5, "road": float("nan")}])
def test_explicit_invalid_weights_fail_both_public_entry_points(invalid):
    with pytest.raises(ValidationError):
        build_candidates(clusters=[], weights=invalid)
    with pytest.raises(ValidationError):
        optimize_budget(candidates=[], budget_won=1, weights=invalid)
