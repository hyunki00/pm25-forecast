"""features · grades가 기획서대로 동작하는지 확인 (pytest)."""
import numpy as np
import pandas as pd

from forecaster.config import FEATURES, FEATURES_BASE, HORIZON, INPUT_HOURS
from forecaster.features import add_west, build_features, fill_short_gaps, make_windows, tab_features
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
    X, y, d, _ = make_windows(full, features=FEATURES_BASE)
    assert X.shape[1:] == (INPUT_HOURS, len(FEATURES_BASE)) and y.shape[1] == HORIZON
    assert len(X) == 200 - INPUT_HOURS - HORIZON + 1
    gappy = build_features(fake_obs(drop=range(100, 106)))
    assert len(make_windows(gappy, features=FEATURES_BASE)[0]) < len(X)    # 빈칸이 걸친 윈도우는 버림


def test_wind_is_circular():
    f = build_features(fake_obs())
    assert abs(f["wind_cos"].iloc[0] - np.cos(np.deg2rad(350))) < 1e-6


def test_grades_and_baselines():
    assert [to_grade(v) for v in (15, 16, 35, 36, 75, 76)] == ["좋음", "보통", "보통", "나쁨", "나쁨", "매우나쁨"]
    window = np.arange(72, dtype=float)[None, :]
    assert (baseline_b1(window[:, -1]) == 71).all()
    assert (baseline_b2(window) == np.arange(48, 72)).all()
    assert (best_baseline_mae(np.array([1, 5]), np.array([3, 2])) == [1, 2]).all()


def test_add_west_mean_and_tab_features():
    seoul = build_features(fake_obs())
    t = seoul["observed_at"]
    west = pd.concat([pd.DataFrame({"district": "백령도", "observed_at": t, "pm25": 10.0}),
                      pd.DataFrame({"district": "연희", "observed_at": t, "pm25": 30.0}),
                      pd.DataFrame({"district": "덕적도", "observed_at": t, "pm25": 99.0})])   # 목록에 없는 곳은 무시
    west.loc[west["district"].eq("연희") & (t.reindex(west.index) == t.iloc[5]), "pm25"] = np.nan
    out = add_west(seoul, west)
    assert out["west_pm25"].iloc[0] == 20.0          # 두 곳 평균
    assert out["west_pm25"].iloc[5] == 10.0          # 한 곳만 있으면 그 값
    X, y, d, _ = make_windows(out)                    # 최종 입력 15개
    assert X.shape[2] == len(FEATURES) == 15
    T = tab_features(X, d)
    assert T.shape == (len(X), 27)   # 요약 숫자 26개 + 구 and (T[:, -1] == d).all()


def test_future_weather_features_window():
    from forecaster.config import FUTURE_FEATURES
    from forecaster.features import future_weather_features
    t = pd.date_range("2024-01-01", periods=60, freq="h")
    w = pd.DataFrame({"observed_at": t, "temp": np.arange(60.0), "humidity": 50.0,
                      "wind_speed": np.arange(60.0) % 5, "wind_sin": 1.0, "wind_cos": 0.0, "rain": np.nan})
    w.loc[10, "rain"] = 2.0
    F = future_weather_features(w, [t[5], t[40]])
    f = dict(zip(FUTURE_FEATURES, F[0]))
    assert abs(f["fws_0_6"] - 10 / 6) < 1e-5      # 5~10시 풍속 평균
    assert f["frain_0_6"] == 2.0 and f["frain_6_12"] == 0.0   # 비 빈칸 = 0
    assert f["ftemp_24"] == 24.0                    # 28시 기온 - 4시 기온
    assert np.isnan(F[1]).any()                     # 앞으로 24시간 중 자료 밖 구간이 있으면 그 칸은 NaN (학습 땐 이런 창은 뺌)
