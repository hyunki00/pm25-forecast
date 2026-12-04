"""학습과 서비스가 같이 쓰는 특징 만들기.

노트북 · 배치(jobs/hourly.py)가 모두 이 파일만 쓴다.
여기를 고치면 모델을 다시 학습해야 한다 (config.json의 FEATURES와 맞추기).
"""
import numpy as np
import pandas as pd

from .config import (DISTRICT_ID, FEATURES, FUTURE_FEATURES, HORIZON, INPUT_HOURS, MAX_INTERP_HOURS, TARGET,
                     WEST_STATIONS)


def add_time_features(df: pd.DataFrame, time_col: str = "observed_at") -> pd.DataFrame:
    """시각 · 요일 · 월을 sin/cos로 (23시와 0시가 가깝게)."""
    t = pd.to_datetime(df[time_col])
    df = df.copy()
    df["hour_sin"] = np.sin(2 * np.pi * t.dt.hour / 24)
    df["hour_cos"] = np.cos(2 * np.pi * t.dt.hour / 24)
    df["dow_sin"] = np.sin(2 * np.pi * t.dt.day_of_week / 7)
    df["dow_cos"] = np.cos(2 * np.pi * t.dt.day_of_week / 7)
    df["month_sin"] = np.sin(2 * np.pi * (t.dt.month - 1) / 12)
    df["month_cos"] = np.cos(2 * np.pi * (t.dt.month - 1) / 12)
    return df


def add_wind_features(df: pd.DataFrame, dir_col: str = "wind_dir") -> pd.DataFrame:
    """풍향(도)을 sin/cos로 (359도와 1도가 가깝게)."""
    rad = np.deg2rad(df[dir_col].astype(float))
    df = df.copy()
    df["wind_sin"] = np.sin(rad)
    df["wind_cos"] = np.cos(rad)
    return df


def fill_short_gaps(df: pd.DataFrame, cols, time_col: str = "observed_at") -> pd.DataFrame:
    """한 구의 시간순 데이터에서 짧은 빈칸만 선형 보간. 긴 빈칸은 NaN으로 남긴다."""
    df = df.sort_values(time_col).set_index(time_col)
    full = pd.date_range(df.index.min(), df.index.max(), freq="h")
    df = df.reindex(full)
    for c in cols:
        s = df[c]
        gap = s.isna().groupby(s.notna().cumsum()).transform("sum")  # 빈칸 덩어리 길이
        filled = s.interpolate(limit_area="inside")
        df[c] = filled.where(~(s.isna() & (gap > MAX_INTERP_HOURS)))
    df.index.name = time_col
    return df.reset_index()


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """측정값 + 날씨가 합쳐진 표 → 모델 입력 특징 표.

    필요한 열: district, observed_at, pm25, pm10, temp, humidity, wind_speed, wind_dir, rain
    """
    out = []
    for name, g in df.groupby("district"):
        g = fill_short_gaps(g.drop(columns=["district"]),
                            ["pm25", "pm10", "temp", "humidity", "wind_speed", "wind_dir", "rain"])
        g["district"] = name
        out.append(g)
    df = pd.concat(out, ignore_index=True)
    df = add_wind_features(df)
    df = add_time_features(df)
    df["district_id"] = df["district"].map(DISTRICT_ID)
    return df


def add_west(df: pd.DataFrame, west: pd.DataFrame) -> pd.DataFrame:
    """서쪽 측정소(백령도 · 연희) PM2.5 평균을 시각별 열 west_pm25로 붙인다 (E6).

    west: district, observed_at, pm25 열이 있는 표 (확정자료 air_west.csv.gz 또는 DB의 실시간 값).
    두 곳 중 한 곳만 값이 있으면 그 값을 쓰고, 3시간 이하 빈칸만 채운다 (서울과 같은 기준).
    """
    df = df.drop(columns="west_pm25", errors="ignore")
    w = west[west["district"].isin(WEST_STATIONS)]
    if w.empty or w["pm25"].isna().all():
        return df.assign(west_pm25=np.nan)
    w = (w.pivot_table(index="observed_at", columns="district", values="pm25")
          .mean(axis=1).rename("west_pm25").reset_index())
    w = fill_short_gaps(w, ["west_pm25"])
    return df.merge(w, on="observed_at", how="left")


def tab_features(X: np.ndarray, district_ids: np.ndarray, features=FEATURES) -> np.ndarray:
    """72시간 창 (N, 72, 특징 수) → 표 한 줄씩 (N, 요약 숫자 수). B3(그래디언트 부스팅) 입력.

    최근 값 · 이동평균 · 최근 변화 · 지금 날씨 · 시각 · 서쪽 값 · 구.
    값은 scaler로 바뀐 상태 그대로 써도 된다 (나무 모델은 크기 단위와 상관없음).
    """
    P = list(features).index
    pm = X[:, :, P("pm25")]
    cols = [pm[:, -1], pm[:, -2], pm[:, -3], pm[:, -6], pm[:, -12], pm[:, -24],   # 최근 값
            pm[:, -6:].mean(1), pm[:, -24:].mean(1), pm.mean(1),                   # 이동평균
            pm[:, -1] - pm[:, -4],                                                  # 최근 3시간 변화
            X[:, -6:, P("rain")].sum(1)]                                            # 최근 6시간 비
    west = [f for f in features if f.startswith("west")]
    for f in ["pm10", "temp", "humidity", "wind_speed", "wind_sin", "wind_cos", "rain",
              "hour_sin", "hour_cos", "dow_sin", "dow_cos", "month_sin", "month_cos"] + west:
        cols.append(X[:, -1, P(f)])                                                 # 지금 값
    for f in west:
        cols.append(X[:, -6:, P(f)].mean(1))                                        # 서쪽 최근 6시간 평균
    cols.append(np.asarray(district_ids, dtype=np.float32))                         # 구 (마지막 열 = 범주)
    return np.column_stack(cols).astype(np.float32)


def _window_mean(v: np.ndarray, start: np.ndarray, a: int, b: int, how="mean") -> np.ndarray:
    """v[start+a : start+b]의 평균(또는 합). 범위를 벗어나거나 빈칸이 있으면 NaN. 누적합으로 한 번에 계산."""
    ok = ~np.isnan(v)
    cs = np.concatenate([[0.0], np.cumsum(np.where(ok, v, 0.0))])
    cn = np.concatenate([[0], np.cumsum(ok)])
    lo, hi = start + a, start + b
    valid = (lo >= 0) & (hi <= len(v))
    lo_c, hi_c = np.clip(lo, 0, len(v)), np.clip(hi, 0, len(v))
    total, count = cs[hi_c] - cs[lo_c], cn[hi_c] - cn[lo_c]
    out = total / (b - a) if how == "mean" else total
    return np.where(valid & (count == b - a), out, np.nan)


def future_weather_features(weather: pd.DataFrame, starts) -> np.ndarray:
    """앞으로 24시간 날씨 요약 (E10). 반환 (N, 12), 순서는 config.FUTURE_FEATURES.

    weather: 시각마다 한 줄 (observed_at, temp, humidity, wind_speed, wind_sin, wind_cos, rain). 서울 한 곳.
             학습 땐 실제로 일어난 날씨(ASOS), 서비스 땐 기상청 단기예보를 넣는다.
    starts: 각 예측의 첫 시각 (= 지금 + 1시간). make_windows가 돌려주는 target_times
    """
    w = weather.drop_duplicates("observed_at").set_index("observed_at").sort_index()
    w = w.reindex(pd.date_range(w.index.min(), w.index.max(), freq="h"))
    w["rain"] = w["rain"].fillna(0.0)                       # 강수 빈칸 = 비 안 옴
    pos = w.index.get_indexer(pd.to_datetime(starts))       # 각 예측 첫 시각의 위치 (없으면 -1)
    pos = np.where(pos < 0, -10_000, pos)                   # 없는 시각은 범위 밖으로 → NaN
    col = {c: w[c].to_numpy(dtype=float) for c in ["temp", "humidity", "wind_speed", "wind_sin", "wind_cos", "rain"]}
    f = {
        "fws_0_6": _window_mean(col["wind_speed"], pos, 0, 6),
        "fws_6_12": _window_mean(col["wind_speed"], pos, 6, 12),
        "fws_12_24": _window_mean(col["wind_speed"], pos, 12, 24),
        "frain_0_6": _window_mean(col["rain"], pos, 0, 6, "sum"),
        "frain_6_12": _window_mean(col["rain"], pos, 6, 12, "sum"),
        "frain_12_24": _window_mean(col["rain"], pos, 12, 24, "sum"),
        "fsin_0_12": _window_mean(col["wind_sin"], pos, 0, 12),
        "fcos_0_12": _window_mean(col["wind_cos"], pos, 0, 12),
        "fsin_12_24": _window_mean(col["wind_sin"], pos, 12, 24),
        "fcos_12_24": _window_mean(col["wind_cos"], pos, 12, 24),
        "ftemp_24": _window_mean(col["temp"], pos, 23, 24) - _window_mean(col["temp"], pos, -1, 0),
        "fhum_12_24": _window_mean(col["humidity"], pos, 12, 24),
    }
    return np.column_stack([f[k] for k in FUTURE_FEATURES]).astype(np.float32)


def make_windows(df: pd.DataFrame, scaler=None, features=FEATURES):
    """구별 슬라이딩 윈도우. 빈칸(NaN)이 하나라도 있는 윈도우는 버린다 (가짜 값 만들지 않기).

    features: 입력 특징 목록 (실험용으로 특징을 더할 때만 바꿈. 첫 번째는 반드시 pm25 — 잔차 예측이 0번을 씀)

    반환: X (N, 72, 특징 수), y (N, 24), district_ids (N,), target_times (N,)
    """
    X, Y, D, T = [], [], [], []
    for name, g in df.groupby("district"):
        g = g.sort_values("observed_at")
        feats = g[features].astype(np.float32)
        feats = (scaler.transform(feats) if scaler is not None else feats.to_numpy()).astype(np.float32)
        target = g[TARGET].to_numpy(dtype=np.float32)
        times = g["observed_at"].to_numpy()
        ok = ~np.isnan(feats).any(axis=1) & ~np.isnan(target)
        for s in range(0, len(g) - INPUT_HOURS - HORIZON + 1):
            e = s + INPUT_HOURS
            if ok[s:e + HORIZON].all():
                X.append(feats[s:e]); Y.append(target[e:e + HORIZON])
                D.append(DISTRICT_ID[name]); T.append(times[e])
    return (np.stack(X) if X else np.empty((0, INPUT_HOURS, len(features)), np.float32),
            np.stack(Y) if Y else np.empty((0, HORIZON), np.float32),
            np.array(D, dtype=np.int64), np.array(T))


def latest_window(df: pd.DataFrame, district: str, scaler, features=FEATURES):
    """서비스용: 한 구의 최근 72시간 → 모델 입력 1개 (1, 72, 특징 수). 빈칸이 있으면 None."""
    g = df[df["district"] == district].sort_values("observed_at").tail(INPUT_HOURS)
    if len(g) < INPUT_HOURS or g[features].isna().any().any():
        return None
    x = scaler.transform(g[features].astype(np.float32)).astype(np.float32)   # 표 그대로 → 특징 이름 확인
    return x[None, ...]
