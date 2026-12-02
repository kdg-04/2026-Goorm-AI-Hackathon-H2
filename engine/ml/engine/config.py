"""엔진 설정 로더. YAML 파일에서 설정을 읽는다."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from ml.engine.types import validate_weights


def _default_config_path() -> Path:
    return Path(__file__).resolve().parent.parent / "adapters" / "cityflow_risk.yaml"


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """설정 파일을 로드한다. None이면 기본 경로를 사용한다."""
    if config_path is None:
        env = os.environ.get("CITYFLOW_CONFIG")
        path = Path(env) if env else _default_config_path()
    else:
        path = Path(config_path)

    if not path.exists():
        raise FileNotFoundError(f"설정 파일 없음: {path}")

    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


_DEFAULTS = {
    "weights": {"safety": 0.5, "road": 0.5, "equity": 0.1},
    "analysis_years": 5,
    "discount_rate": 0.045,
    "price_base_year": 2025,
    "solver_time_limit_ms": 10_000,
    "solver_seed": 42,
    "tie_break": ["score_desc", "id_asc"],
}


def get_default(key: str) -> Any:
    if key == "weights":
        return get_default_weights()
    return _DEFAULTS.get(key)


def get_default_weights() -> dict[str, float]:
    return dict(_DEFAULTS["weights"])


def resolve_weights(weights: dict[str, float] | None) -> dict[str, float]:
    """Apply defaults only when the whole weights object is omitted."""
    if weights is None:
        return get_default_weights()
    validate_weights(weights)
    resolved = dict(weights)
    resolved.setdefault("equity", 0)
    return resolved
