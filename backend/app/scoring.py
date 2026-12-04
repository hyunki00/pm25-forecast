"""예보 성적표 계산 (어제 예보 채점 화면).

실제 운영 중에 쌓인 예측(forecasts)과 측정값(observations)으로:
- 날짜별 평균 오차(MAE) · 지금 값 유지(B1)의 오차 · 개선율 · 등급 적중률
- 서울 하루 평균 등급: 실제 vs 에어캐스트(전날 예보) vs 에어코리아 공식 예보
- 그날 시간별 서울 평균: 실제 vs 전날 예보 vs 지금 값 유지
"""
from datetime import date, datetime, time, timedelta

import pandas as pd
from sqlalchemy import select

from forecaster.config import DISTRICTS
from forecaster.db import Forecast, Observation, OfficialForecast
from forecaster.grades import to_grade


def _load(s, start: datetime, end: datetime):
    """[start, end) 를 대상으로 한, 실제값이 채워진 예측 + 그 기간 측정값."""
    fc = pd.read_sql(select(Forecast.district, Forecast.issued_at, Forecast.target_at, Forecast.pm25_pred,
                            Forecast.grade_pred, Forecast.pm25_actual)
                     .where(Forecast.target_at >= start, Forecast.target_at < end,
                            Forecast.pm25_actual.is_not(None)), s.bind)
    # B1(지금 값 유지)를 계산하려면 '예측을 만든 시각'의 측정값도 필요 → 하루 앞까지 읽기
    obs = pd.read_sql(select(Observation.district, Observation.observed_at, Observation.pm25)
                      .where(Observation.observed_at >= start - timedelta(days=1), Observation.observed_at < end,
                             Observation.district.in_(DISTRICTS)), s.bind)
    if fc.empty:
        return fc, obs
    fc = fc.merge(obs.rename(columns={"observed_at": "issued_at", "pm25": "b1"}),
                  on=["district", "issued_at"], how="left")
    return fc, obs


def _day_summary(fc: pd.DataFrame) -> dict:
    """한 날짜 묶음의 점수."""
    err = (fc["pm25_pred"] - fc["pm25_actual"]).abs()
    b1 = fc.dropna(subset=["b1"])
    b1_err = (b1["b1"] - b1["pm25_actual"]).abs()
    mae, b1_mae = float(err.mean()), float(b1_err.mean()) if len(b1) else None
    hit = (fc["grade_pred"] == fc["pm25_actual"].map(to_grade)).mean()
    return {"mae": round(mae, 2), "b1_mae": round(b1_mae, 2) if b1_mae else None,
            "improvement": round(1 - mae / b1_mae, 3) if b1_mae else None,
            "grade_hit": round(float(hit), 3), "n": int(len(fc))}


def _previous_day_forecast(fc: pd.DataFrame, day: date) -> pd.DataFrame:
    """'전날 예보': 그날 0시 전에 만든 예측 중 구마다 가장 늦은 것 (사람이 전날 밤 확인하는 예보)."""
    midnight = datetime.combine(day, time())
    prev = fc[fc["issued_at"] < midnight]
    if prev.empty:
        return prev
    last = prev.groupby("district")["issued_at"].transform("max")
    return prev[prev["issued_at"] == last]


def day_report(s, day: date) -> dict:
    start = datetime.combine(day, time())
    fc, obs = _load(s, start, start + timedelta(days=1))
    official = s.get(OfficialForecast, day)
    out = {"date": day, "official_grade": official.grade if official else None,
           "summary": None, "daily_grade": None, "hourly": [], "districts": []}
    if fc.empty:
        return out
    out["summary"] = _day_summary(fc)

    # 구별 점수 (오차 큰 순)
    per = [{"district": d, **_day_summary(g)} for d, g in fc.groupby("district")]
    out["districts"] = sorted(per, key=lambda r: -r["mae"])

    # 시간별 서울 평균: 실제 vs 전날 예보 vs 지금 값 유지(전날 예보를 만든 시각의 값)
    prev = _previous_day_forecast(fc, day)
    actual = obs[(obs["observed_at"] >= start)].groupby("observed_at")["pm25"].mean()
    if not prev.empty:
        pred = prev.groupby("target_at")["pm25_pred"].mean()
        b1 = prev.groupby("target_at")["b1"].mean()
        for t in pred.index:
            out["hourly"].append({"time": t, "actual": _r(actual.get(t)), "forecast": _r(pred[t]), "b1": _r(b1[t])})
        out["issued_at"] = prev["issued_at"].max()
        # 서울 하루 평균 등급 (공식 예보도 하루 평균 기준)
        out["daily_grade"] = {
            "actual": to_grade(actual.mean()) if len(actual) else None,
            "ours": to_grade(pred.mean()),
            "official": out["official_grade"],
            "actual_mean": _r(actual.mean()) if len(actual) else None,
            "ours_mean": _r(pred.mean()),
        }
    return out


def history(s, days: int, until: date) -> list[dict]:
    """최근 며칠의 날짜별 점수 (오래된 날짜부터)."""
    start = datetime.combine(until - timedelta(days=days - 1), time())
    fc, obs = _load(s, start, datetime.combine(until + timedelta(days=1), time()))
    if fc.empty:
        return []
    fc["day"] = fc["target_at"].dt.date
    obs["day"] = obs["observed_at"].dt.date
    officials = {o.target_date: o.grade for o in s.scalars(
        select(OfficialForecast).where(OfficialForecast.target_date >= start.date(),
                                       OfficialForecast.target_date <= until))}
    rows = []
    for day, g in fc.groupby("day"):
        prev = _previous_day_forecast(g, day)
        actual = obs.loc[obs["day"] == day, "pm25"]
        rows.append({"date": day, **_day_summary(g),
                     "actual_grade": to_grade(actual.mean()) if actual.notna().any() else None,
                     "our_grade": to_grade(prev["pm25_pred"].mean()) if not prev.empty else None,
                     "official_grade": officials.get(day)})
    return rows


def _r(v):
    return None if v is None or pd.isna(v) else round(float(v), 1)
