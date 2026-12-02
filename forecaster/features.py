"""학습과 서비스가 같이 쓰는 특징 만들기.

노트북 · 배치(jobs/hourly.py)가 모두 이 파일만 쓴다.
여기를 고치면 모델을 다시 학습해야 한다 (config.json의 FEATURES와 맞추기).
"""
import numpy as np
import pandas as pd

from .config import DISTRICT_ID, FEATURES, HORIZON, INPUT_HOURS, MAX_INTERP_HOURS, TARGET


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


def make_windows(df: pd.DataFrame, scaler=None, features=FEATURES):
    """구별 슬라이딩 윈도우. 빈칸(NaN)이 하나라도 있는 윈도우는 버린다 (가짜 값 만들지 않기).

    features: 입력 특징 목록 (실험용으로 특징을 더할 때만 바꿈. 첫 번째는 반드시 pm25 — 잔차 예측이 0번을 씀)

    반환: X (N, 72, 특징 수), y (N, 24), district_ids (N,), target_times (N,)
    """
    X, Y, D, T = [], [], [], []
    for name, g in df.groupby("district"):
        g = g.sort_values("observed_at")
        feats = g[features].to_numpy(dtype=np.float32)
        if scaler is not None:
            feats = scaler.transform(feats).astype(np.float32)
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
    x = scaler.transform(g[features].to_numpy(dtype=np.float32)).astype(np.float32)
    return x[None, ...]
