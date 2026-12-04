"""모델 정의 · 저장 · 불러오기 · 예측.

서비스 모델 = **MLP + B3(그래디언트 부스팅) 앙상블** (12/3 비교 결과, 검증 개선율 16.6%).
LSTM(build_model)은 비교용으로 노트북에서만 쓴다.
"""
import json
from pathlib import Path

import numpy as np

from .config import DISTRICTS, FEATURES, FUTURE_FEATURES, HORIZON, INPUT_HOURS, WEST_STATIONS
from .features import tab_features

ARTIFACTS = Path(__file__).resolve().parent.parent / "artifacts"


def build_model(n_features=len(FEATURES), hidden=64, layers=2, dropout=0.2, n_districts=len(DISTRICTS), emb=4,
                pm25_mean=0.0, pm25_std=1.0):
    """비교용 LSTM: 2층 → 마지막 시점 → Linear 64→32→24. 구 ID는 작은 임베딩으로 더한다."""
    import torch
    from torch import nn

    class PM25LSTM(nn.Module):
        def __init__(self):
            super().__init__()
            self.district_emb = nn.Embedding(n_districts, emb)
            self.lstm = nn.LSTM(n_features + emb, hidden, num_layers=layers,
                                batch_first=True, dropout=dropout)
            self.head = nn.Sequential(nn.Linear(hidden, 32), nn.ReLU(), nn.Linear(32, HORIZON))
            self.register_buffer("pm25_mean", torch.tensor(float(pm25_mean)))
            self.register_buffer("pm25_std", torch.tensor(float(pm25_std)))

        def forward(self, x, district_id):
            e = self.district_emb(district_id).unsqueeze(1).expand(-1, x.size(1), -1)
            out, _ = self.lstm(torch.cat([x, e], dim=2))
            last = x[:, -1, 0] * self.pm25_std + self.pm25_mean   # 지금 PM2.5 (원래 단위). FEATURES[0] = pm25
            return self.head(out[:, -1, :]) + last.unsqueeze(1)    # 지금 값 + 앞으로의 변화량

    return PM25LSTM()


def build_mlp(n_features=len(FEATURES), pm25_mean=0.0, pm25_std=1.0, n_districts=len(DISTRICTS), emb=4,
              dropout=0.3, n_future=0):
    """서비스용 MLP: 72시간 × 특징을 순서 없이 한 줄로 펼쳐 256 → 64 → 24. 구 ID는 임베딩.
    n_future: 앞으로 24시간 날씨 요약 숫자 수 (E10, 0이면 안 씀)."""
    import torch
    from torch import nn

    class PM25MLP(nn.Module):
        def __init__(self):
            super().__init__()
            self.district_emb = nn.Embedding(n_districts, emb)
            self.net = nn.Sequential(
                nn.Linear(INPUT_HOURS * n_features + emb + n_future, 256), nn.ReLU(), nn.Dropout(dropout),
                nn.Linear(256, 64), nn.ReLU(), nn.Linear(64, HORIZON))
            # 지금 값을 원래 단위로 되돌리는 데 필요 → 모델 파일(.pth)에 같이 저장됨
            self.register_buffer("pm25_mean", torch.tensor(float(pm25_mean)))
            self.register_buffer("pm25_std", torch.tensor(float(pm25_std)))

        def forward(self, x, district_id, future=None):
            parts = [x.flatten(1), self.district_emb(district_id)]                 # (배치, 72×특징 수 + 4)
            if future is not None:
                parts.append(future)                                                # + 앞으로의 날씨 (E10)
            h = torch.cat(parts, dim=1)
            last = x[:, -1, 0] * self.pm25_std + self.pm25_mean                     # 지금 PM2.5 (원래 단위)
            return self.net(h) + last.unsqueeze(1)                                  # 지금 값 + 변화량

    return PM25MLP()


class Ensemble:
    """MLP와 B3(예측 시간마다 하나씩, 그래디언트 부스팅 24개)의 예측 평균.
    fscaler가 있으면 E10: 앞으로 24시간 날씨 요약(config.FUTURE_FEATURES)도 입력으로 받는다."""

    def __init__(self, mlp, b3_models, scaler, features=FEATURES, fscaler=None):
        self.mlp, self.b3, self.scaler, self.features, self.fscaler = mlp, b3_models, scaler, list(features), fscaler

    @property
    def uses_future(self):
        return self.fscaler is not None

    def predict(self, x: np.ndarray, district_ids, future: np.ndarray | None = None) -> np.ndarray:
        """x: (N, 72, 특징 수) scaler 적용된 값, future: (N, 12) 원래 단위 → (N, 24) PM2.5."""
        import torch
        d = np.atleast_1d(np.asarray(district_ids, dtype=np.int64))
        extra_mlp, T = [], tab_features(x, d, self.features)
        if self.uses_future:
            if future is None:
                raise ValueError("이 모델은 앞으로 24시간 날씨(future)가 필요합니다")
            future = np.asarray(future, dtype=np.float32).reshape(len(d), -1)
            extra_mlp = [torch.from_numpy(self.fscaler.transform(future).astype(np.float32))]
            T = np.column_stack([T, future])                            # B3는 원래 단위 그대로
        self.mlp.eval()
        with torch.inference_mode():
            p_mlp = self.mlp(torch.from_numpy(x), torch.from_numpy(d), *extra_mlp).numpy()
        last = x[:, -1, 0] * self.scaler.scale_[0] + self.scaler.mean_[0]   # 지금 PM2.5 (원래 단위)
        p_b3 = np.column_stack([last + m.predict(T) for m in self.b3])         # B3도 변화량을 예측
        return np.clip((p_mlp + p_b3) / 2, 0, None)


def save_artifacts(mlp, b3_models, scaler, metrics: dict, version: str, folder: Path = ARTIFACTS, fscaler=None):
    """노트북에서 학습이 끝나면 호출. 배치 · 백엔드는 이 파일들만 읽는다.
    fscaler: E10(앞으로의 날씨)을 쓰는 모델이면 그 scaler. 없으면 E6 방식."""
    import joblib
    import sklearn
    import torch
    folder.mkdir(parents=True, exist_ok=True)
    torch.save(mlp.state_dict(), folder / "mlp.pth")
    joblib.dump(b3_models, folder / "b3.joblib", compress=3)
    joblib.dump(scaler, folder / "scaler.pkl")
    if fscaler is not None:
        joblib.dump(fscaler, folder / "fscaler.pkl")
    else:
        (folder / "fscaler.pkl").unlink(missing_ok=True)
    (folder / "config.json").write_text(json.dumps({
        "version": version, "model": "MLP + B3(그래디언트 부스팅) 앙상블" + (" + 앞으로의 날씨" if fscaler is not None else ""),
        "features": FEATURES, "west_stations": WEST_STATIONS,
        "future_features": FUTURE_FEATURES if fscaler is not None else [],   # E10
        "input_hours": INPUT_HOURS, "horizon": HORIZON, "districts": DISTRICTS,
        "sklearn_version": sklearn.__version__,   # B3 파일은 같은 버전의 scikit-learn으로 읽어야 안전
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")


def load_artifacts(folder: Path = ARTIFACTS):
    """(앙상블, scaler, config) 또는 아직 학습 전이면 None."""
    if not (folder / "mlp.pth").exists():
        return None
    import joblib
    import sklearn
    import torch
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    if config["features"] != FEATURES:
        raise RuntimeError("config.json의 특징 순서가 코드와 다릅니다. 모델을 다시 학습하세요.")
    if config.get("sklearn_version") and config["sklearn_version"] != sklearn.__version__:
        print(f"[주의] 모델은 scikit-learn {config['sklearn_version']}로 저장됨, 지금은 {sklearn.__version__}. "
              "requirements-job.txt의 버전을 맞추세요.")
    future = config.get("future_features") or []
    if future and future != FUTURE_FEATURES:
        raise RuntimeError("config.json의 앞으로의 날씨 특징이 코드와 다릅니다. 모델을 다시 학습하세요.")
    scaler = joblib.load(folder / "scaler.pkl")
    fscaler = joblib.load(folder / "fscaler.pkl") if future else None
    mlp = build_mlp(n_future=len(future))
    mlp.load_state_dict(torch.load(folder / "mlp.pth", map_location="cpu"))
    mlp.eval()
    return Ensemble(mlp, joblib.load(folder / "b3.joblib"), scaler, fscaler=fscaler), scaler, config


def predict(model, x: np.ndarray, district_id: int, future: np.ndarray | None = None) -> np.ndarray:
    """x: (1, 72, 특징 수), future: (1, 12) 앞으로 24시간 날씨 요약 → 앞으로 24시간 PM2.5 (음수는 0으로)."""
    return model.predict(x, [district_id], future)[0]
