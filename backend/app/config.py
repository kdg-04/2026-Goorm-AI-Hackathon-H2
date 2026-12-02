from __future__ import annotations
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MOCK_DATA_DIR = BASE_DIR / "mock_data"

API_V1_PREFIX = "/api/v1"

COMPLAINTS_PATH = os.environ.get("CITYFLOW_COMPLAINTS_PATH")
DATA_DIR = os.environ.get("CITYFLOW_DATA_DIR")
ENGINE_DATA_DIR = os.environ.get("CITYFLOW_ENGINE_DATA_DIR")
ENGINE_MODEL_PATH = os.environ.get("CITYFLOW_ENGINE_MODEL_PATH")

KAKAO_JS_APP_KEY = os.environ.get("KAKAO_JS_APP_KEY")

OPENAI_API_KEY = os.environ.get("CITYFLOW_OPENAI_API_KEY")
