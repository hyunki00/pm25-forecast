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

app = FastAPI(title="에어캐스트 서울 API")
app.add_middleware(CORSMiddleware, allow_origins=(os.getenv("CORS_ORIGINS") or "http://localhost:5173").split(","),
                   allow_methods=["GET"], allow_headers=["*"])
create_tables()


def latest_time(s):
    return s.scalar(select(func.max(Observation.observed_at)))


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
                        "tomorrow_peak": peak,
                        "tomorrow_grade": to_grade(peak) if peak is not None else None})
    return {"updated_at": last, "districts": out}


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
            "actual": [{"time": o.observed_at, "pm25": o.pm25} for o in actual],
            "forecast": [{"time": f.target_at, "pm25": round(f.pm25_pred, 1), "grade": f.grade_pred} for f in fc]}


@app.get("/api/accuracy")
def accuracy(date_: date | None = Query(None, alias="date")):
    """어제 예보 채점: 해당 날짜를 대상으로 한 예측 vs 실제, 구별 MAE, 공식 예보 등급."""
    with Session() as s:
        day = date_ or ((latest_time(s) or datetime.now()) - timedelta(days=1)).date()
        rows = s.execute(select(Forecast.district, func.avg(Forecast.abs_error), func.count())
                         .where(func.date(Forecast.target_at) == day, Forecast.abs_error.is_not(None))
                         .group_by(Forecast.district)).all()
        official = s.get(OfficialForecast, day)
    return {"date": day, "official_grade": official.grade if official else None,
            "districts": [{"district": d, "mae": round(m, 2), "n": n} for d, m, n in rows]}


@app.get("/api/metrics")
def metrics():
    """노트북이 만든 테스트 성능 (metrics.json)."""
    f = ARTIFACTS / "metrics.json"
    if not f.exists():
        return {"ready": False}
    return {"ready": True, **json.loads(f.read_text(encoding="utf-8"))}
