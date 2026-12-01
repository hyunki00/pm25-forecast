"""LSTM 모델 정의 · 저장 · 불러오기 · 예측."""
import json
from pathlib import Path

import numpy as np

from .config import DISTRICTS, FEATURES, HORIZON, INPUT_HOURS

ARTIFACTS = Path(__file__).resolve().parent.parent / "artifacts"


def build_model(n_features=len(FEATURES), hidden=64, layers=2, dropout=0.2, n_districts=len(DISTRICTS), emb=4,
                pm25_mean=0.0, pm25_std=1.0):
    """기획서 M2: LSTM 2층 → 마지막 시점 → Linear 64→32→24. 구 ID는 작은 임베딩으로 더한다."""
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


def save_artifacts(model, scaler, metrics: dict, version: str, folder: Path = ARTIFACTS):
    """노트북에서 학습이 끝나면 호출. 배치 · 백엔드는 이 파일들만 읽는다."""
    import joblib
    import torch
    folder.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), folder / "best_model.pth")
    joblib.dump(scaler, folder / "scaler.pkl")
    (folder / "config.json").write_text(json.dumps({
        "version": version, "features": FEATURES, "input_hours": INPUT_HOURS, "horizon": HORIZON,
        "districts": DISTRICTS,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")


def load_artifacts(folder: Path = ARTIFACTS):
    """(model, scaler, config) 또는 아직 학습 전이면 None."""
    if not (folder / "best_model.pth").exists():
        return None
    import joblib
    import torch
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    if config["features"] != FEATURES:
        raise RuntimeError("config.json의 특징 순서가 코드와 다릅니다. 모델을 다시 학습하세요.")
    model = build_model()
    model.load_state_dict(torch.load(folder / "best_model.pth", map_location="cpu"))
    model.eval()
    return model, joblib.load(folder / "scaler.pkl"), config


def predict(model, x: np.ndarray, district_id: int) -> np.ndarray:
    """x: (1, 72, 특징 수) → 앞으로 24시간 PM2.5 (음수는 0으로)."""
    import torch
    with torch.inference_mode():
        y = model(torch.from_numpy(x), torch.tensor([district_id]))
    return np.clip(y.numpy()[0], 0, None)
