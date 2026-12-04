"""매시간 배치 (GitHub Actions에서 실행): 수집 → 예측 → 지난 예측 채점 → 공식 예보 저장.

로컬 실행:  python -m jobs.hourly
서비스키 없이 흐름만 확인:  python -m jobs.hourly --dry-run
"""
import argparse
import random
from datetime import datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import delete, func, select

from forecaster import collect
from forecaster.config import DISTRICT_ID, DISTRICTS, HORIZON, INPUT_HOURS, WEST_STATIONS
from forecaster.db import Forecast, Observation, OfficialForecast, Session, create_tables
from forecaster.features import add_west, add_wind_features, build_features, future_weather_features, latest_window
from forecaster.grades import to_grade
from forecaster.model import load_artifacts, predict

KST = timezone(timedelta(hours=9))


def now_kst():
    return datetime.now(KST).replace(tzinfo=None)


def upsert_observations(s, rows):
    """여러 줄을 한 번에 저장 (같은 구 · 시각이면 덮어쓰기).

    s.merge()는 줄마다 DB에 '있나?'를 물어봐서, GitHub(미국) ↔ Supabase 왕복이 수백 번 생겨 매우 느리다.
    → 해당 범위를 한 번에 읽어 두고, 있는 줄은 값만 바꾸고 없는 줄만 새로 넣는다.
    """
    rows = [r for r in rows if r.get("observed_at") is not None]
    if not rows:
        return
    names = {r["district"] for r in rows}
    t0 = min(r["observed_at"] for r in rows)
    have = {(o.district, o.observed_at): o for o in s.scalars(
        select(Observation).where(Observation.district.in_(names), Observation.observed_at >= t0))}
    for r in rows:
        o = have.get((r["district"], r["observed_at"]))
        if o is None:
            o = Observation(**r)
            s.add(o)
            have[(r["district"], r["observed_at"])] = o
        else:
            for k, v in r.items():
                setattr(o, k, v)


def step_collect(s, dry_run):
    """1. 측정값 + 날씨를 observations에 저장 (같은 구 · 시각이면 덮어쓰기). 서쪽 측정소도 같은 표에 저장."""
    now = now_kst()
    if dry_run:  # 서비스키 없이 흐름 확인용 가짜 값
        hour = now.replace(minute=0, second=0, microsecond=0)
        air = [{"district": d, "observed_at": hour, "pm25": random.uniform(5, 40),
                "pm10": random.uniform(10, 60), "status": "정상"} for d in DISTRICTS]
        weather = {"temp": 3.0, "humidity": 55.0, "wind_speed": 2.1, "wind_dir": 270.0, "rain": 0.0}
    else:
        prev = s.scalar(select(func.max(Observation.observed_at))  # 지난번까지 저장된 마지막 시각 (서울 25개 구)
                        .where(Observation.district.in_(DISTRICTS)))
        air = collect.fetch_seoul_air()
        latest = max(r["observed_at"] for r in air)
        if prev is None or latest - prev > timedelta(hours=1):
            # GitHub가 실행을 건너뛰어 빈 시간이 생김 → 25개 구의 최근 값을 다시 받아 채움.
            # 하루 넘게 비었으면(또는 처음이면) 한 달치를 받아 72시간 입력까지 한 번에 채움
            term = "DAILY" if prev is not None and latest - prev <= timedelta(hours=23) else "MONTH"
            print(f"[수집] 빈 시간 발견 (마지막 저장 {prev}) → 다시 받기 ({term})")
            air = [row for d in DISTRICTS for row in collect.fetch_station_day(d, term)]
            air = [r for r in air if r["observed_at"] > latest - timedelta(hours=INPUT_HOURS + 24)]   # 날씨는 최근 것만 조회 가능
        weather, hours = {}, sorted({r["observed_at"] for r in air})
        old_hours = [h for h in hours if h < latest - timedelta(hours=22)]   # 초단기실황은 최근 하루만 조회됨
        if old_hours:
            try:
                weather.update(collect.fetch_asos_range(old_hours[0], old_hours[-1]))   # 하루 넘은 시간은 ASOS로
            except Exception as e:
                print(f"[수집] ASOS 날씨 실패: {e}")
        for h in hours:
            if h not in weather:
                # 그 시각 날씨. 아직 안 올라왔으면 한 시간 전 값으로 대신함
                weather[h] = collect.fetch_weather_at(h) or collect.fetch_weather_at(h - timedelta(hours=1))
    upsert_observations(s, [{**row, **(weather if dry_run else (weather.get(row["observed_at"]) or {}))}
                            for row in air])
    latest = max(r["observed_at"] for r in air)  # 가장 최근 측정 시각 (실행 지연과 무관하게 기준으로 씀)
    step_collect_west(s, latest, dry_run)
    s.commit()
    return latest


def step_collect_west(s, latest, dry_run):
    """1-1. 서쪽 측정소(백령도 · 연희) PM2.5 → observations (날씨 없이). 모델 입력 west_pm25의 재료.

    매번 최근 24시간을 받아 빈 시간도 함께 채운다 (측정소 2곳 × 1번 = 호출 2번).
    최근 72시간이 아직 덜 모였으면(처음 배포 때) 한 달치를 받아 한 번에 채운다.
    """
    if dry_run:
        upsert_observations(s, [{"district": st, "observed_at": latest - timedelta(hours=k),
                                 "pm25": random.uniform(5, 40), "status": "정상"}
                                for st in WEST_STATIONS for k in range(INPUT_HOURS + 6)])
        return
    have = s.scalar(select(func.count()).select_from(Observation).where(
        Observation.district.in_(WEST_STATIONS), Observation.observed_at > latest - timedelta(hours=INPUT_HOURS)))
    term = "DAILY" if have >= INPUT_HOURS * len(WEST_STATIONS) * 0.8 else "MONTH"
    for st in WEST_STATIONS:
        try:
            rows = collect.fetch_station_day(st, term)
        except Exception as e:  # 서쪽 값이 하루 이틀 없어도 수집 전체는 멈추지 않게
            print(f"[수집] 서쪽 {st} 실패: {e}")
            continue
        upsert_observations(s, rows)
        print(f"[수집] 서쪽 {st}: {len(rows)}시간 ({term})")


def future_weather(obs, latest, dry_run):
    """E10 입력: 앞으로 24시간 날씨 요약 (1, 12) + 예보를 못 받았을 때 붙일 표시.

    기상청 단기예보로 latest+1 ~ +24시간을 채우고, 예보가 없는 시간은 지금 날씨를 그대로 이어 씀 (비는 0).
    """
    wcols = ["temp", "humidity", "wind_speed", "wind_dir", "rain"]
    now_w = obs[obs["district"].isin(DISTRICTS) & (obs["observed_at"] == latest)][wcols].mean()
    fc, note = {}, ""
    if not dry_run:
        try:
            fc = collect.fetch_vilage_fcst(now_kst())
        except Exception as e:  # 예보가 안 와도 예측은 계속 (지금 날씨 유지로 대신)
            print(f"[예측] 단기예보 실패 → 지금 날씨 유지로 대신: {e}")
    rows = [{"observed_at": latest, **now_w.to_dict()}]
    missing = 0
    for h in range(1, HORIZON + 1):
        t = latest + timedelta(hours=h)
        f = fc.get(t)
        if f and all(f.get(c) is not None for c in wcols):
            rows.append({"observed_at": t, **{c: f[c] for c in wcols}})
        else:
            missing += 1
            rows.append({"observed_at": t, **now_w.to_dict(), "rain": 0.0})
    if missing:
        note = " 날씨예보 일부없음" if missing < HORIZON else " 날씨예보 없음"
    print(f"[예측] 앞으로 24시간 날씨: 단기예보 {HORIZON - missing}/{HORIZON}시간"
          + (" (나머지는 지금 날씨 유지로 대신)" if missing else ""))
    wx = add_wind_features(pd.DataFrame(rows))
    return future_weather_features(wx, [latest + timedelta(hours=1)]), note


def step_predict(s, latest, dry_run=False):
    """2. 구마다 최근 72시간 (+ 앞으로 24시간 날씨 예보) → MLP + B3 앙상블 → 24시간 예측을 forecasts에 저장."""
    art = load_artifacts()
    if art is None:
        print("[예측] 아직 학습된 모델(artifacts/mlp.pth)이 없어 건너뜀")
        return 0
    model, scaler, config = art
    since = latest - timedelta(hours=INPUT_HOURS + 6)
    obs = pd.read_sql(select(Observation).where(Observation.observed_at > since), s.bind)
    if obs.empty:
        return 0
    seoul = obs[obs["district"].isin(DISTRICTS)]
    west = obs[obs["district"].isin(WEST_STATIONS)]
    feats = add_west(build_features(seoul), west)   # 서울 14개 특징 + 서쪽 평균 west_pm25
    future, note = (future_weather(obs, latest, dry_run) if model.uses_future else (None, ""))
    s.execute(delete(Forecast).where(Forecast.issued_at == latest))   # 같은 시각에 다시 돌면 새 예측으로 교체 (한 번에)
    n = 0
    for d in DISTRICTS:
        x, version = latest_window(feats, d, scaler), config["version"] + note
        if x is None:
            # 측정소 고장(예: 양천구 통신장애)으로 길게 비었으면, 그 시각 서울 다른 구들의 평균으로 채워 예측하고 '추정'으로 표시
            x, version = latest_window(fill_from_seoul_mean(feats, d), d, scaler), f"{config['version']}{note} 추정"
            if x is None:
                print(f"[예측] {d}: 최근 72시간 입력이 부족해 건너뜀")
                continue
            print(f"[예측] {d}: 측정값 빈칸을 서울 평균으로 채워 예측 (추정)")
        for h, v in enumerate(predict(model, x, DISTRICT_ID[d], future), start=1):
            s.add(Forecast(district=d, issued_at=latest, target_at=latest + timedelta(hours=h),
                           pm25_pred=float(v), grade_pred=to_grade(v), model_version=version))
        n += 1
    s.commit()
    return n


def fill_from_seoul_mean(feats, district):
    """한 구의 PM2.5 · PM10 빈칸을 같은 시각 다른 구들의 평균으로 채운 표 (날씨 · 서쪽 값은 원래 모든 구가 같음)."""
    out = feats.copy()
    mine = out["district"] == district
    for c in ("pm25", "pm10"):
        mean = out[~mine].groupby("observed_at")[c].mean()
        out.loc[mine, c] = out.loc[mine, c].fillna(out.loc[mine, "observed_at"].map(mean))
    return out


def step_score(s, latest):
    """3. 실제값이 들어온 지난 예측에 오차 채우기 (어제 예보 채점 · G11의 재료)."""
    rows = s.scalars(select(Forecast).where(Forecast.pm25_actual.is_(None),
                                            Forecast.target_at <= latest,
                                            Forecast.target_at > latest - timedelta(hours=HORIZON + 24))).all()
    if not rows:
        return 0
    obs = {(o.district, o.observed_at): o for o in s.scalars(select(Observation).where(   # 한 번에 읽기
        Observation.observed_at >= min(f.target_at for f in rows), Observation.observed_at <= latest))}
    n = 0
    for f in rows:
        o = obs.get((f.district, f.target_at))
        if o is not None and o.pm25 is not None:
            f.pm25_actual = o.pm25
            f.abs_error = abs(f.pm25_pred - o.pm25)
            n += 1
    s.commit()
    return n


def step_official(s, dry_run):
    """4. 하루 한 번(오후 6시대) 공식 예보 저장 → 운영 기간 비교(G9)."""
    now = now_kst()
    if dry_run or now.hour < 17:  # 공식 예보는 오후 5시 발표 → 그 뒤 첫 실행 때 저장
        return
    for it in collect.fetch_official_forecast(now):
        for part in it.get("informGrade", "").split(","):
            if part.strip().startswith("서울"):
                s.merge(OfficialForecast(target_date=datetime.strptime(it["informData"], "%Y-%m-%d").date(),
                                         grade=part.split(":")[1].strip(), announced_at=now))
    s.commit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="서비스키 없이 가짜 값으로 흐름만 확인")
    args = ap.parse_args()
    create_tables()
    with Session() as s:
        latest = step_collect(s, args.dry_run)
        print(f"[수집] 최근 측정 시각 {latest:%Y-%m-%d %H:%M}")
        print(f"[예측] {step_predict(s, latest, args.dry_run)}개 구 예측 저장")
        print(f"[채점] {step_score(s, latest)}개 예측에 실제값 채움")
        step_official(s, args.dry_run)


if __name__ == "__main__":
    main()
