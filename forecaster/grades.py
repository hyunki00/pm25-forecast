"""농도 → 등급, 기준선(B1 · B2 · B*) 계산."""
import numpy as np

from .config import GRADES


def to_grade(pm25: float) -> str:
    """측정값은 정수로 발표되므로 반올림한 값으로 등급을 정한다 (35.4 → 35 → 보통)."""
    pm25 = int(pm25 + 0.5)
    for limit, name in GRADES:
        if pm25 <= limit:
            return name
    return GRADES[-1][1]


def baseline_b1(x_pm25_last: np.ndarray, horizon: int = 24) -> np.ndarray:
    """B1 지금 값 유지: 마지막 측정값을 24시간 그대로."""
    return np.repeat(x_pm25_last[:, None], horizon, axis=1)


def baseline_b2(x_pm25_window: np.ndarray, horizon: int = 24) -> np.ndarray:
    """B2 어제 같은 시간: 입력 윈도우의 마지막 24시간을 그대로 다음 24시간으로."""
    return x_pm25_window[:, -horizon:]


def mae_by_horizon(pred: np.ndarray, true: np.ndarray) -> np.ndarray:
    """예측 시간(1~24시간 뒤)별 MAE, 길이 24."""
    return np.abs(pred - true).mean(axis=0)


def best_baseline_mae(b1_mae: np.ndarray, b2_mae: np.ndarray) -> np.ndarray:
    """B*: 예측 시간마다 B1 · B2 중 MAE가 더 낮은 쪽 (validation에서 고른 뒤 test에 적용)."""
    return np.minimum(b1_mae, b2_mae)


def improvement(model_mae: np.ndarray, base_mae: np.ndarray) -> np.ndarray:
    """개선율 = (기준 MAE − 모델 MAE) / 기준 MAE. 목표: 평균 0.20 이상."""
    return (base_mae - model_mae) / base_mae
