"""features · grades가 기획서대로 동작하는지 확인 (pytest)."""
import numpy as np
import pandas as pd

from forecaster.config import FEATURES, HORIZON, INPUT_HOURS
from forecaster.features import build_features, fill_short_gaps, make_windows
from forecaster.grades import baseline_b1, baseline_b2, best_baseline_mae, to_grade


def fake_obs(hours=200, district="강남구", drop=()):
    t = pd.date_range("2024-01-01", periods=hours, freq="h")
    df = pd.DataFrame({"district": district, "observed_at": t,
                       "pm25": 20 + 10 * np.sin(np.arange(hours) / 24 * 2 * np.pi), "pm10": 40.0,
                       "temp": 1.0, "humidity": 50.0, "wind_speed": 2.0, "wind_dir": 350.0, "rain": 0.0})
    return df.drop(index=list(drop))


def test_short_gap_filled_long_gap_kept():
    df = fake_obs(drop=[10, 11] + list(range(50, 56)))  # 2시간 빈칸, 6시간 빈칸
    out = fill_short_gaps(df.drop(columns="district"), ["pm25"])
    assert len(out) == 200
    assert out["pm25"].iloc[10:12].notna().all()   # 3시간 이하 → 채움
    assert out["pm25"].iloc[50:56].isna().all()    # 긴 빈칸 → 그대로


def test_windows_skip_gaps():
    full = build_features(fake_obs())
    X, y, d, _ = make_windows(full)
    assert X.shape[1:] == (INPUT_HOURS, len(FEATURES)) and y.shape[1] == HORIZON
    assert len(X) == 200 - INPUT_HOURS - HORIZON + 1
    gappy = build_features(fake_obs(drop=range(100, 106)))
    assert len(make_windows(gappy)[0]) < len(X)    # 빈칸이 걸친 윈도우는 버림


def test_wind_is_circular():
    f = build_features(fake_obs())
    assert abs(f["wind_cos"].iloc[0] - np.cos(np.deg2rad(350))) < 1e-6


def test_grades_and_baselines():
    assert [to_grade(v) for v in (15, 16, 35, 36, 75, 76)] == ["좋음", "보통", "보통", "나쁨", "나쁨", "매우나쁨"]
    window = np.arange(72, dtype=float)[None, :]
    assert (baseline_b1(window[:, -1]) == 71).all()
    assert (baseline_b2(window) == np.arange(48, 72)).all()
    assert (best_baseline_mae(np.array([1, 5]), np.array([3, 2])) == [1, 2]).all()
