# CityFlow AI Backend

도로 파손 민원의 위험 평가·예산 최적화·보고서 API 서버.

## 요구 사항

- **Python 3.12** 필수 (엔진 ML 모델이 scikit-learn 1.8.0으로 저장됨)
- engine-3.1 디렉토리 (팀장 엔진)

## 설치

```bash
# 가상환경 생성 (backend 밖)
/opt/homebrew/bin/python3.12 -m venv ~/연암공과대학교/해커톤/cityflow-venv312
source ~/연암공과대학교/해커톤/cityflow-venv312/bin/activate

# 의존성 설치
pip install -r requirements.txt
```

## 실행

```bash
source ~/연암공과대학교/해커톤/cityflow-venv312/bin/activate

CITYFLOW_DATA_DIR=engine-3.1 \
CITYFLOW_ENGINE_DATA_DIR=engine-3.1 \
uvicorn app.main:app --reload --env-file .env
```

## 테스트

```bash
# 조건 1: 환경변수 없이
pytest tests/

# 조건 2: 엔진 연동
CITYFLOW_DATA_DIR=engine-3.1 CITYFLOW_ENGINE_DATA_DIR=engine-3.1 pytest tests/

# 조건 3: 엔진 + 정제본
CITYFLOW_DATA_DIR=engine-3.1 CITYFLOW_ENGINE_DATA_DIR=engine-3.1 \
CITYFLOW_CLEANED_DATA_DIR=engine-3.1/data pytest tests/
```
