"""예측 점검: 지금 예보가 왜 이렇게 나왔는지 숫자로 확인 (DB에는 아무것도 쓰지 않음).

실행:  python -m jobs.diagnose            (강남구 · 강서구 · 노원구)
       python -m jobs.diagnose 마포구 송파구

보여 주는 것
1. 서울 평균 PM2.5 최근 24시간 (지금 실제로 어떤지)
2. 기상청 단기예보로 만든 '앞으로 24시간 날씨' 12개 숫자 vs 학습 데이터에서의 보통 범위
3. 구별 예측: ① 단기예보를 넣었을 때  ② 날씨가 지금 그대로라고 했을 때  ③ 지금 값 유지(B1)
4. 24시간 전에 낸 예보 채점: 시간별 실제 · 예보 · 지금 값 유지 (서울 평균)
5. 같은 시각으로 돌아가 '실제로 일어난 날씨'로 다시 예측 → 틀린 원인이 날씨 예보인지 모델인지
"""
import sys
from datetime import timedelta

import numpy as np
import pandas as pd
from sqlalchemy import func, select

from forecaster.config import DISTRICT_ID, DISTRICTS, FUTURE_FEATURES, HORIZON, INPUT_HOURS, WEST_STATIONS
from forecaster.db import Forecast, Observation, Session
from forecaster.features import add_west, add_wind_features, build_features, future_weather_features, latest_window
from forecaster.model import load_artifacts
from jobs.hourly import fill_from_seoul_mean, future_weather


def main():
    names = sys.argv[1:] or ["강남구", "강서구", "노원구"]
    model, scaler, config = load_artifacts()
    print(f"모델 {config['version']} · 앞으로의 날씨 사용: {model.uses_future}")
    with Session() as s:
        latest = s.scalar(select(func.max(Observation.observed_at)).where(Observation.district.in_(DISTRICTS)))
        obs = pd.read_sql(select(Observation).where(Observation.observed_at > latest - timedelta(hours=INPUT_HOURS + 6)), s.bind)
    seoul, west = obs[obs["district"].isin(DISTRICTS)], obs[obs["district"].isin(WEST_STATIONS)]

    print(f"\n1) 서울 평균 PM2.5 최근 24시간 (마지막 {latest:%m-%d %H시})")
    avg = seoul.groupby("observed_at")["pm25"].mean().tail(24).round(0)
    print("   " + " ".join(f"{t:%H}시:{v:.0f}" for t, v in avg.items()))
    print(f"   서쪽(백령도·연희) 최근: {west.groupby('observed_at')['pm25'].mean().tail(6).round(0).tolist()}")

    feats = add_west(build_features(seoul), west)
    f_real, note = future_weather(obs, latest, dry_run=False)
    f_keep, _ = future_weather(obs, latest, dry_run=True)   # 예보 없이 '지금 날씨 그대로'
    print(f"\n2) 앞으로 24시간 날씨 요약 (단기예보{note or ' 정상'})")
    fs = model.fscaler
    for k, v, keep, mu, sd in zip(FUTURE_FEATURES, f_real[0], f_keep[0], fs.mean_, fs.scale_):
        z = (v - mu) / sd
        flag = "  ← 학습 때 드문 값" if abs(z) > 2.5 else ""
        print(f"   {k:12s} 예보 {v:7.2f} | 지금 그대로 {keep:7.2f} | 학습 평균 {mu:6.2f} ± {sd:5.2f}{flag}")

    print("\n3) 구별 예측 (1 · 6 · 12 · 18 · 24시간 뒤)")
    for d in names:
        x = latest_window(feats, d, scaler)
        if x is None:
            x = latest_window(fill_from_seoul_mean(feats, d), d, scaler)
        if x is None:
            print(f"   {d}: 입력 부족")
            continue
        now = x[0, -1, 0] * scaler.scale_[0] + scaler.mean_[0]
        pick = [0, 5, 11, 17, 23]
        p_real = model.predict(x, [DISTRICT_ID[d]], f_real)[0][pick]
        p_keep = model.predict(x, [DISTRICT_ID[d]], f_keep)[0][pick]
        print(f"   {d} (지금 {now:.0f})")
        print(f"      ① 단기예보 넣음   {np.round(p_real).astype(int).tolist()}")
        print(f"      ② 날씨 지금 그대로 {np.round(p_keep).astype(int).tolist()}")
        print(f"      ③ 지금 값 유지     {[round(now)] * 5}")

    report_yesterday(latest)
    replay_with_actual_weather(model, scaler, latest - timedelta(hours=HORIZON))


def report_yesterday(latest):
    """4. 24시간 전에 낸 예보를 지금까지 들어온 실제값으로 채점 (서울 25개 구 평균)."""
    issued = latest - timedelta(hours=HORIZON)
    with Session() as s:
        fc = pd.read_sql(select(Forecast).where(Forecast.issued_at == issued, Forecast.district.in_(DISTRICTS)), s.bind)
        ob = pd.read_sql(select(Observation.district, Observation.observed_at, Observation.pm25).where(
            Observation.district.in_(DISTRICTS), Observation.observed_at >= issued), s.bind)
    print(f"\n4) {issued:%m-%d %H시}에 낸 예보 채점 (서울 평균)")
    if fc.empty:
        print("   그 시각 예보가 없음")
        return
    print(f"   모델 버전: {', '.join(sorted(fc['model_version'].unique()))}")
    base = ob[ob["observed_at"] == issued].set_index("district")["pm25"]          # 지금 값 유지(B1)
    m = fc.merge(ob, left_on=["district", "target_at"], right_on=["district", "observed_at"])
    m["b1"] = m["district"].map(base)
    m = m.dropna(subset=["pm25", "b1"])
    if m.empty:
        print("   아직 채점할 실제값이 없음")
        return
    hourly = m.groupby("target_at")[["pm25", "pm25_pred", "b1"]].mean().round(0)
    print("   시각   실제  예보  지금값유지")
    for t, r in hourly.iterrows():
        print(f"   {t:%d일 %H시} {r.pm25:4.0f} {r.pm25_pred:5.0f} {r.b1:6.0f}")
    mae, b1 = (m["pm25_pred"] - m["pm25"]).abs().mean(), (m["b1"] - m["pm25"]).abs().mean()
    print(f"   평균 오차(구별): 예보 {mae:.2f} · 지금 값 유지 {b1:.2f} → 개선 {(1 - mae / b1) * 100:.1f}%  ({len(m)}칸)")


def replay_with_actual_weather(model, scaler, issued):
    """5. 그 시각으로 돌아가, 날씨 예보 대신 '실제로 일어난 날씨'를 넣고 다시 예측.
    → 많이 맞아지면 틀린 원인은 기상청 예보, 그래도 틀리면 모델 자체."""
    end = issued + timedelta(hours=HORIZON)
    with Session() as s:
        obs = pd.read_sql(select(Observation).where(Observation.observed_at > issued - timedelta(hours=INPUT_HOURS + 6),
                                                    Observation.observed_at <= end), s.bind)
    seoul = obs[obs["district"].isin(DISTRICTS)]
    west = obs[obs["district"].isin(WEST_STATIONS)]
    print(f"\n5) {issued:%m-%d %H시}로 돌아가 '실제로 일어난 날씨'를 넣고 다시 예측")
    wx = seoul[seoul["observed_at"] >= issued].groupby("observed_at")[
        ["temp", "humidity", "wind_speed", "wind_dir", "rain"]].mean().reset_index()
    if len(wx) < HORIZON + 1:
        print(f"   실제 날씨가 아직 {len(wx)}/{HORIZON + 1}시간뿐이라 건너뜀")
        return
    f_act = future_weather_features(add_wind_features(wx), [issued + timedelta(hours=1)])
    print("   실제 날씨 요약: " + " · ".join(f"{k} {v:.2f}" for k, v in zip(FUTURE_FEATURES, f_act[0])))
    feats = add_west(build_features(seoul[seoul["observed_at"] <= issued]), west[west["observed_at"] <= issued])
    actual = seoul.set_index(["district", "observed_at"])["pm25"]
    err_new, err_b1 = [], []
    for d in DISTRICTS:
        x = latest_window(feats, d, scaler)
        if x is None:
            x = latest_window(fill_from_seoul_mean(feats, d), d, scaler)
        if x is None:
            continue
        now = x[0, -1, 0] * scaler.scale_[0] + scaler.mean_[0]
        p = model.predict(x, [DISTRICT_ID[d]], f_act)[0]
        for h in range(HORIZON):
            a = actual.get((d, issued + timedelta(hours=h + 1)))
            if a is not None and not np.isnan(a):
                err_new.append(abs(p[h] - a))
                err_b1.append(abs(now - a))
    if not err_new:
        print("   채점할 실제값이 없음")
        return
    mae, b1 = np.mean(err_new), np.mean(err_b1)
    print(f"   평균 오차: 실제 날씨로 다시 예측 {mae:.2f} · 지금 값 유지 {b1:.2f} → 개선 {(1 - mae / b1) * 100:.1f}%")


if __name__ == "__main__":
    main()
