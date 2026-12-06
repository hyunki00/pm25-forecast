"""읽기 전용 API. 수집 · 예측은 GitHub Actions 배치가 하고, 여기는 DB를 읽기만 한다.

실행 (저장소 맨 위 폴더에서):  uvicorn backend.app.main:app --reload --port 8000
"""
import json
import os
from datetime import date, datetime, timedelta

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from forecaster.config import DISTRICTS
from forecaster.db import Forecast, Observation, OfficialForecast, Session, create_tables
from forecaster.grades import to_grade
from forecaster.model import ARTIFACTS

from . import scoring

app = FastAPI(title="에어캐스트 서울 API")
# 화면(프론트) 주소 목록. 쉼표로 여러 개, 띄어쓰기 · 끝의 / 가 섞여 있어도 되게 정리
ORIGINS = [o.strip().rstrip("/") for o in (os.getenv("CORS_ORIGINS") or "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS,
                   allow_methods=["GET"], allow_headers=["*"])
create_tables()


def latest_time(s):
    return s.scalar(select(func.max(Observation.observed_at)).where(Observation.district.in_(DISTRICTS)))   # 서쪽 측정소 제외


@app.get("/api/health")
def health():
    with Session() as s:
        last = latest_time(s)
    cfg = ARTIFACTS / "config.json"
    version = json.loads(cfg.read_text(encoding="utf-8"))["version"] if cfg.exists() else None
    return {"status": "ok", "last_observed_at": last, "model_version": version}


@app.get("/api/districts")
def districts():
    """25개 구: 지금 측정값 · 등급, 내일 최고 예측 등급."""
    with Session() as s:
        last = latest_time(s)
        # 측정소 고장으로 서울 평균을 채워 만든 예보 (모델 버전 끝에 '추정')
        versions = dict(s.execute(select(Forecast.district, Forecast.model_version)
                                  .where(Forecast.issued_at == last).distinct()).all()) if last else {}
        out = []
        for d in DISTRICTS:
            o = s.get(Observation, (d, last)) if last else None
            tomorrow = (last or datetime.now()).date() + timedelta(days=1)
            peak = s.scalar(select(func.max(Forecast.pm25_pred)).where(
                Forecast.district == d, Forecast.issued_at == last,
                func.date(Forecast.target_at) == tomorrow)) if last else None
            out.append({"district": d,
                        "pm25": o.pm25 if o else None,
                        "grade": to_grade(o.pm25) if o and o.pm25 is not None else None,
                        "tomorrow_peak": round(peak, 1) if peak is not None else None,
                        "tomorrow_grade": to_grade(peak) if peak is not None else None,
                        "estimated": versions.get(d, "").endswith("추정")})
    return {"updated_at": last, "districts": out}


@app.get("/api/forecast-all")
def forecast_all():
    """지도 재생용: 25개 구 × 앞으로 24시간 예측을 한 번에.

    {"issued_at", "times": [24개 시각], "districts": {구: [{"pm25", "grade"} × 24]}, "estimated": [구, ...]}
    구마다 가장 최근 예측을 쓰고, 기준 시각표에 없는 칸은 null.
    """
    with Session() as s:
        issued = s.scalar(select(func.max(Forecast.issued_at)))
        if issued is None:
            return {"issued_at": None, "times": [], "districts": {}, "estimated": []}
        times = [issued + timedelta(hours=h) for h in range(1, 25)]
        # 구마다 가장 최근에 만든 예측 (어떤 구는 입력 부족으로 한 시간 전 예측일 수 있음)
        latest_by = select(Forecast.district, func.max(Forecast.issued_at).label("t")).group_by(Forecast.district).subquery()
        rows = s.execute(select(Forecast).join(latest_by, (Forecast.district == latest_by.c.district)
                                               & (Forecast.issued_at == latest_by.c.t))
                         .where(Forecast.target_at.in_(times))).scalars().all()
    idx = {t: i for i, t in enumerate(times)}
    out = {d: [None] * 24 for d in DISTRICTS}
    estimated = set()
    for f in rows:
        if f.district in out:
            out[f.district][idx[f.target_at]] = {"pm25": round(f.pm25_pred, 1), "grade": f.grade_pred}
            if f.model_version.endswith("추정"):
                estimated.add(f.district)
    return {"issued_at": issued, "times": times, "districts": out, "estimated": sorted(estimated)}


@app.get("/api/forecast/{district}")
def forecast(district: str):
    """지난 24시간 실제값 + 앞으로 24시간 예측."""
    if district not in DISTRICTS:
        raise HTTPException(404, "서울 25개 구 이름이 아닙니다")
    with Session() as s:
        last = latest_time(s)
        if last is None:
            return {"district": district, "updated_at": None, "actual": [], "forecast": []}
        actual = s.scalars(select(Observation).where(
            Observation.district == district, Observation.observed_at > last - timedelta(hours=24)
        ).order_by(Observation.observed_at)).all()
        issued = s.scalar(select(func.max(Forecast.issued_at)).where(Forecast.district == district))
        fc = s.scalars(select(Forecast).where(Forecast.district == district, Forecast.issued_at == issued)
                       .order_by(Forecast.target_at)).all() if issued else []
    return {"district": district, "updated_at": last, "issued_at": issued,
            "estimated": bool(fc) and fc[0].model_version.endswith("추정"),
            "actual": [{"time": o.observed_at, "pm25": o.pm25} for o in actual],
            "forecast": [{"time": f.target_at, "pm25": round(f.pm25_pred, 1), "grade": f.grade_pred} for f in fc]}


@app.get("/api/accuracy")
def accuracy(date_: date | None = Query(None, alias="date")):
    """예보 성적표 (하루): 평균 오차 · 지금 값 유지 대비 개선율 · 등급 적중률,
    서울 하루 평균 등급(실제 / 에어캐스트 / 공식 예보), 시간별 실제 vs 전날 예보, 구별 오차."""
    with Session() as s:
        day = date_ or ((latest_time(s) or datetime.now()) - timedelta(days=1)).date()
        return scoring.day_report(s, day)


@app.get("/api/accuracy/history")
def accuracy_history(days: int = Query(14, ge=1, le=60)):
    """최근 며칠의 날짜별 성적 (정확도 추이 그래프용). 오늘은 아직 덜 채점돼서 어제까지."""
    with Session() as s:
        until = ((latest_time(s) or datetime.now()) - timedelta(days=1)).date()
        return {"until": until, "days": scoring.history(s, days, until)}


@app.get("/api/metrics")
def metrics():
    """노트북이 만든 테스트 성능 (metrics.json)."""
    f = ARTIFACTS / "metrics.json"
    if not f.exists():
        return {"ready": False}
    return {"ready": True, **json.loads(f.read_text(encoding="utf-8"))}
