# 에어캐스트 서울 (AirCast Seoul) 🌫️

서울 25개 구의 앞으로 24시간 초미세먼지(PM2.5)를 매시간 예측하고, 웹에서 서울 지도 · 구별 예보 · 예보 성적표 · 모델 성능을 보여 주는 개인 프로젝트입니다.

- **모델:** MLP + 그래디언트 부스팅 앙상블. 입력은 지난 72시간 측정값 · 날씨 · 서쪽(백령도 · 연희) 미세먼지 + **기상청 단기예보(앞으로 24시간 바람 · 비 · 기온)**. 예보 오차에 강하도록 학습 때 날씨에 일부러 오차를 섞음
- **성능 (테스트 2025):** 지금 값 유지 대비 평균 오차 **7.65 → 5.68 ㎍/㎥**, 시간대별 개선율 평균 **24.0%** (검증에서 날씨 예보 오차를 흉내 내면 23.6%)

- 기획서: `미세먼지_예보_AI_프로젝트_기획서_v2.docx`
- 제출: **2026-12-23**

## 구조

```
GitHub Actions (매시간)          Colab (학습)
  수집 → 예측 → 채점               노트북 → artifacts/
        │                               │
        ▼                               ▼
   PostgreSQL  ◀── 읽기 ── FastAPI ◀── Vite React
```

| 폴더 | 내용 |
|---|---|
| `forecaster/` | 노트북 · 배치 · 백엔드가 **같이 쓰는** 코드 (설정, 특징 만들기, 모델, DB, API 호출) |
| `jobs/hourly.py` | 매시간 배치: 수집 → 예측 → 지난 예측 채점 → 공식 예보 저장 |
| `jobs/diagnose.py` | 예측 점검: 날씨 예보 입력 확인, 어제 예보 채점, 실제 날씨로 다시 예측해 원인 구분 (DB 읽기만) |
| `notebooks/` | 01 데이터 수집 · 전처리 · 탐색, 02 기준 모델 · LSTM · MLP · B3 · 앙상블 · E10 학습 · 평가 |
| `artifacts/` | 학습 결과 (mlp.pth, b3.joblib, scaler.pkl, fscaler.pkl, config.json, metrics.json) |
| `backend/` | 읽기 전용 API (FastAPI) |
| `frontend/` | 웹 화면 (Vite React, Tailwind, Recharts) |
| `.github/workflows/hourly.yml` | 매시간 예약 실행 |
| `tests/` | 특징 · 등급 · 기준선 테스트 |

> `forecaster/features.py`를 고치면 모델을 다시 학습해야 합니다. 학습 때와 서비스 때 특징 계산이 조금만 달라도 예측이 조용히 틀어집니다.

## 처음 실행하기

### 1. Python (저장소 맨 위 폴더에서)

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS · Linux: source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-dev.txt
copy .env.example .env            # macOS · Linux: cp .env.example .env  → 서비스키 채우기
pytest -q                         # 테스트 4개 통과 확인
```

### 2. 배치 (서비스키 없이 흐름만 확인)

```bash
python -m jobs.hourly --dry-run   # 가짜 값으로 data/pm25.db에 저장
python -m jobs.hourly             # 서비스키를 넣은 뒤 실제 수집
```

### 3. 백엔드

```bash
uvicorn backend.app.main:app --reload --port 8000
```

→ http://localhost:8000/docs

### 4. 프론트엔드

```bash
cd frontend
npm install
npm run dev
```

→ http://localhost:5173

## 배포할 때 (3주차)

1. **DB**: Supabase 또는 Neon에서 무료 PostgreSQL을 만들고 주소를 받기 (`postgresql+psycopg://...`)
2. **GitHub Secrets** (Settings → Secrets and variables → Actions): `DATABASE_URL`, `AIRKOREA_SERVICE_KEY`, `KMA_SERVICE_KEY`
3. **Actions** 탭에서 `hourly-forecast`를 한 번 손으로 실행(Run workflow)해 보고, 그다음부터는 매시간 자동
4. **백엔드**: Render 등에 `backend/Dockerfile`로 배포, 환경변수 `DATABASE_URL`, `CORS_ORIGINS`(프론트 주소)
5. **프론트**: Vercel에 `frontend` 폴더 배포, 환경변수 `VITE_API_URL`(백엔드 주소)

## 일정 (11/29 → 12/23)

| 기간 | 단계 | 할 일 | 완료 기준 |
|---|---|---|---|
| 11/29 – 11/30 | 0. 준비 | API 활용 신청, 기상자료개방포털 가입, GitHub 저장소, 확정자료 연도 · 예보 API 과거 자료 범위 확인 | 서비스키 발급, 학습 기간 확정 |
| 12/1 – 12/5 | 1. 데이터 | 원본 받기, 합치기, 결측 처리, G1 · G2. **서비스키가 나오면 바로 배치를 켜서 실측값 쌓기 시작** | `data/merged.parquet`, 매시간 수집 동작 |
| 12/6 – 12/10 | 2. 모델 | B1 · B2 · B* · B3 · MLP · LSTM, 실험 E1~E3 | 시간대별 B* 대비 개선율 |
| 12/11 – 12/12 | 3. 평가 | test 한 번, G3~G8, `save_artifacts` → 커밋 | 배치가 매시간 예측 저장 |
| 12/13 – 12/17 | 4 · 5. 웹 | 무료 DB 연결, 백엔드 배포, 지도 · 구 상세 · 어제 예보 채점 · 대시보드 | 전 화면 동작, 휴대폰 확인 |
| 12/18 – 12/20 | 6. 배포 · 운영 | 프론트 배포, 운영 오차(G11) · 공식 예보 비교(G9) 모으기 | 데모 URL |
| 12/21 – 12/22 | 마무리 | README 결과 요약, 발표 자료, 시연 리허설 | 발표 자료 완성 |
| **12/23** | **제출** | | |

시간이 모자라면: **최소** 노트북(B1 · B2 vs LSTM, G3 · G4 · G5 · G6) → **기본** + 구 상세 화면 → **완성** + 배치 · 지도 · 채점 · 배포

## 서비스키 받기 전에 확인할 것

- `forecaster/collect.py`의 API 주소와 응답 필드 이름(`pm25Value`, `dataTime`, `T1H` 등)이 활용 신청한 API 문서와 같은지
- 에어코리아 확정자료 → `python -m jobs.prepare_air`로 서울만 뽑아 `data/raw/air_seoul.csv.gz` (✅ 11/29)
- 기상청 ASOS CSV의 열 이름 → 노트북 01의 `WCOLS` (✅ 11/29)
- 학습 날씨(ASOS 시간자료)와 서비스 날씨(초단기실황)가 비슷한 값인지 며칠 비교

## 개발 일지

| 날짜 | 단계 | 내용 |
|---|---|---|
| 11/29 | 0. 준비 ✅ | [저장소 뼈대, 매시간 자동 수집 시작, 학습 데이터 정리 (1,861,800행)](docs/devlog/2026-11-29.md) |
| 11/30 | 0. 준비 ✅ | [자동 수집이 건너뛰어도 빈 시간 채우기 (최근 24시간 재수집)](docs/devlog/2026-11-30.md) |
| 12/1 | 1. 데이터 | [미세먼지 + 날씨 합치기, 결측 분석 (테스트 연도 관악구 88일 공백 발견)](docs/devlog/2026-12-01.md) |
| 12/2 | 2. 모델 (미리) | [LSTM 실험 8번: 잔차 예측 · L1 손실 · 서쪽 측정소 입력 → 검증 개선율 12.8% ± 0.3%p](docs/devlog/2026-12-02.md) |
| 12/3 | 2~3. 모델 · 평가 ✅ | [모델 비교 → **MLP + B3 앙상블** 채택, 테스트 개선율 16.7% (MAE 7.65 → 6.31), 배치 연결](docs/devlog/2026-12-03.md) |
| 12/4 | 3~4. 웹 · 모델 개선 ✅ | [웹 화면 5개 (서울 지도 · 24시간 재생 · 예보 성적표 · 대시보드), **E10 앞으로의 날씨 → 테스트 24.5%**, 운영 첫날 '전부 나쁨' 점검](docs/devlog/2026-12-04.md) |
| 12/5 | 운영 검증 | [어제 예보 -25.8% → 실제 날씨로 다시 예측하니 +26.3%: **원인은 기상청 날씨 예보** → **E11 날씨 오차 섞어 학습**: 예보가 빗나간 날 헛경보 43.5 → 37.4%](docs/devlog/2026-12-05.md) |

## 데이터 출처

- 한국환경공단 에어코리아 대기오염정보 (공공데이터포털), 최종확정 측정자료
- 기상청 기상자료개방포털 종관기상관측(ASOS), 초단기실황 · 단기예보
- 서울 열린데이터광장 대기오염 측정정보 · 행정구역 경계(지도)

학습용 프로젝트이며 공식 예보가 아닙니다.
