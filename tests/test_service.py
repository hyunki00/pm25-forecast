"""서비스 쪽 동작 확인 (pytest): 기상청 단기예보 처리 · 앞으로의 날씨 입력 · 모델 예측 · 채점 · API.

API 호출은 모두 가짜 응답으로 바꿔서 서비스키 · 인터넷 없이 돈다. DB는 conftest.py의 임시 SQLite.
"""
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from forecaster import collect
from forecaster.config import DISTRICTS, FUTURE_FEATURES, HORIZON, INPUT_HOURS
from forecaster.db import Base, Forecast, Observation, Session, engine
from forecaster.grades import to_grade

NOW = datetime(2026, 12, 5, 14)   # 테스트 기준 '지금' (마지막 측정 시각)


# ---------- 1. 기상청 단기예보 ----------

@pytest.mark.parametrize("text, mm", [
    ("강수없음", 0.0), ("", 0.0), (None, 0.0), ("1mm 미만", 0.5), ("1.0mm", 1.0),
    ("30.0~50.0mm", 40.0), ("50.0mm 이상", 50.0),
])
def test_pcp_text_to_mm(text, mm):
    assert collect._pcp(text) == mm


def _fake_vilage(base, hours=30):
    """기상청 단기예보 응답 모양 그대로: 시각마다 TMP · REH · WSD · VEC · PCP (+ 안 쓰는 SKY)."""
    items = []
    for h in range(1, hours + 1):
        t = base + timedelta(hours=h)
        d, tm = t.strftime("%Y%m%d"), t.strftime("%H00")
        for cat, v in [("TMP", "5"), ("REH", "70"), ("WSD", "3.2"), ("VEC", "270"),
                       ("PCP", "1mm 미만" if h < 4 else "강수없음"), ("SKY", "1")]:
            items.append({"category": cat, "fcstDate": d, "fcstTime": tm, "fcstValue": v})
    return {"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": items}}}}


@pytest.mark.parametrize("now, base", [
    (datetime(2026, 12, 5, 14, 20), datetime(2026, 12, 5, 14)),   # 14시 발표 + 15분 지남 → 14시
    (datetime(2026, 12, 5, 14, 10), datetime(2026, 12, 5, 11)),   # 아직 15분 안 됨 → 11시
    (datetime(2026, 12, 5, 1, 30), datetime(2026, 12, 4, 23)),    # 새벽 2시 전 → 전날 23시
])
def test_vilage_fcst_picks_latest_base_time(monkeypatch, now, base):
    seen = {}

    def fake_get(url, params):
        seen.update(params)
        return _fake_vilage(base)

    monkeypatch.setattr(collect, "_get", fake_get)
    out = collect.fetch_vilage_fcst(now)
    assert (seen["base_date"], seen["base_time"]) == (base.strftime("%Y%m%d"), base.strftime("%H00"))
    first = out[base + timedelta(hours=1)]
    assert first == {"temp": 5.0, "humidity": 70.0, "wind_speed": 3.2, "wind_dir": 270.0, "rain": 0.5}
    assert out[base + timedelta(hours=5)]["rain"] == 0.0


def test_api_error_message_is_shown(monkeypatch):
    class R:
        def raise_for_status(self): pass
        def json(self): return {"response": {"header": {"resultCode": "30", "resultMsg": "SERVICE KEY IS NOT REGISTERED"}}}

    monkeypatch.setattr(collect.httpx, "get", lambda *a, **k: R())
    with pytest.raises(RuntimeError, match="SERVICE KEY"):
        collect._get("https://example.org/x", {})


# ---------- 2. 앞으로의 날씨 입력 (jobs/hourly.future_weather) ----------

def _obs(hours=INPUT_HOURS + 6, end=NOW, districts=DISTRICTS):
    t = pd.date_range(end=end, periods=hours, freq="h")
    rows = [{"district": d, "observed_at": x, "pm25": 20.0 + i % 5, "pm10": 40.0, "temp": 5.0, "humidity": 60.0,
             "wind_speed": 2.0, "wind_dir": 270.0, "rain": 0.0} for d in districts for i, x in enumerate(t)]
    return pd.DataFrame(rows)


def test_future_weather_uses_forecast(monkeypatch):
    from jobs import hourly
    fc = {NOW + timedelta(hours=h): {"temp": 5.0 + h / 2, "humidity": 80.0, "wind_speed": 4.0, "wind_dir": 90.0,
                                     "rain": 2.0 if h <= 6 else 0.0} for h in range(1, HORIZON + 1)}
    monkeypatch.setattr(hourly.collect, "fetch_vilage_fcst", lambda now: fc)
    f, note = hourly.future_weather(_obs(), NOW, dry_run=False)
    v = dict(zip(FUTURE_FEATURES, f[0]))
    assert f.shape == (1, len(FUTURE_FEATURES)) and note == ""
    assert v["fws_0_6"] == pytest.approx(4.0) and v["frain_0_6"] == pytest.approx(12.0) and v["frain_6_12"] == 0
    assert v["fsin_0_12"] == pytest.approx(1.0, abs=1e-6)          # 동풍(90도)
    assert v["ftemp_24"] == pytest.approx((5.0 + 12) - 5.0)         # 24시간 뒤 기온 - 지금 기온


def test_future_weather_falls_back_when_forecast_missing(monkeypatch):
    from jobs import hourly
    part = {NOW + timedelta(hours=h): {"temp": 5.0, "humidity": 60.0, "wind_speed": 2.0, "wind_dir": 270.0, "rain": 0.0}
            for h in range(1, 13)}
    monkeypatch.setattr(hourly.collect, "fetch_vilage_fcst", lambda now: part)
    f, note = hourly.future_weather(_obs(), NOW, dry_run=False)
    assert note.strip() == "날씨예보 일부없음" and not np.isnan(f).any()

    def boom(now):
        raise RuntimeError("timeout")

    monkeypatch.setattr(hourly.collect, "fetch_vilage_fcst", boom)
    f, note = hourly.future_weather(_obs(), NOW, dry_run=False)
    assert note.strip() == "날씨예보 없음" and not np.isnan(f).any()   # 예보가 안 와도 예측은 계속


# ---------- 3. 서비스 모델 (artifacts/) ----------

def test_saved_model_predicts_24_hours():
    pytest.importorskip("torch")
    from forecaster.config import DISTRICT_ID
    from forecaster.features import add_west, build_features, latest_window
    from forecaster.model import load_artifacts
    from jobs.hourly import future_weather
    art = load_artifacts()
    if art is None:
        pytest.skip("artifacts/ 에 학습된 모델이 없음")
    model, scaler, config = art
    obs = _obs(districts=["강남구", "백령도", "연희"])
    feats = add_west(build_features(obs[obs.district == "강남구"]), obs[obs.district != "강남구"])
    x = latest_window(feats, "강남구", scaler)
    future = future_weather(obs, NOW, dry_run=True)[0] if model.uses_future else None
    p = model.predict(x, [DISTRICT_ID["강남구"]], future)[0]
    assert p.shape == (HORIZON,) and (p >= 0).all()
    assert abs(p[0] - obs[obs.district == "강남구"].pm25.iloc[-1]) < 15   # 1시간 뒤는 지금 값 근처


# ---------- 4. 채점 · API (임시 SQLite) ----------

@pytest.fixture(scope="module")
def db():
    """2개 구 × 나흘치 측정값 + 12/4 18시 · 23시에 낸 24시간 예보 (예보 = 실제 + 2, 배치의 채점 단계처럼 실제값 채움)."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    start = datetime(2026, 12, 3, 0)
    actual = lambda t: 10 + (t.hour % 12) * 3   # 10 ~ 43 (보통 · 나쁨 섞임)
    with Session() as s:
        for d in ("강남구", "종로구"):
            for h in range(96):
                t = start + timedelta(hours=h)
                s.add(Observation(district=d, observed_at=t, pm25=actual(t), pm10=40.0, temp=5.0, humidity=60.0,
                                  wind_speed=2.0, wind_dir=270.0, rain=0.0))
            for iss in (datetime(2026, 12, 4, 18), datetime(2026, 12, 4, 23)):
                for k in range(1, HORIZON + 1):
                    t = iss + timedelta(hours=k)
                    s.add(Forecast(district=d, issued_at=iss, target_at=t, pm25_pred=actual(t) + 2,
                                   grade_pred=to_grade(actual(t) + 2), model_version="test",
                                   pm25_actual=actual(t), abs_error=2.0))
        s.commit()
    yield


def test_day_report_scores_previous_day_forecast(db):
    from backend.app import scoring
    with Session() as s:
        rep = scoring.day_report(s, datetime(2026, 12, 5).date())
    assert rep["summary"]["mae"] == pytest.approx(2.0)                       # 예보가 늘 2 높음
    assert rep["summary"]["b1_mae"] > rep["summary"]["mae"]                  # 지금 값 유지보다 나음
    assert pd.Timestamp(rep["issued_at"]) == pd.Timestamp(2026, 12, 4, 23)   # 그날 0시 전 마지막 예보


def test_api_endpoints(db):
    from fastapi.testclient import TestClient
    from backend.app.main import app
    c = TestClient(app)
    assert c.get("/api/health").status_code == 200
    h = c.get("/api/accuracy/history", params={"days": 3}).json()
    assert any(d["date"] == "2026-12-05" for d in h["days"])
    r = c.get("/api/accuracy", params={"date": "2026-12-05"}).json()
    assert r["summary"]["mae"] == pytest.approx(2.0)
    assert c.get("/api/accuracy/history", params={"days": 999}).status_code == 422   # 최대 60일
