"""예측 점검: 지금 예보가 왜 이렇게 나왔는지 숫자로 확인 (DB에는 아무것도 쓰지 않음).

실행:  python -m jobs.diagnose            (강남구 · 강서구 · 노원구)
       python -m jobs.diagnose 마포구 송파구

보여 주는 것
1. 서울 평균 PM2.5 최근 24시간 (지금 실제로 어떤지)
2. 기상청 단기예보로 만든 '앞으로 24시간 날씨' 12개 숫자 vs 학습 데이터에서의 보통 범위
3. 구별 예측: ① 단기예보를 넣었을 때  ② 날씨가 지금 그대로라고 했을 때  ③ 지금 값 유지(B1)
"""
import sys
from datetime import timedelta

import numpy as np
import pandas as pd
from sqlalchemy import func, select

from forecaster.config import DISTRICT_ID, DISTRICTS, FUTURE_FEATURES, INPUT_HOURS, WEST_STATIONS
from forecaster.db import Observation, Session
from forecaster.features import add_west, build_features, latest_window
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


if __name__ == "__main__":
    main()
