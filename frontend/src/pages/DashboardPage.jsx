import { useEffect, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../api";

// 모델 성능 대시보드: 노트북이 만든 metrics.json (G3~G7)
export default function DashboardPage() {
  const [m, setM] = useState(null);

  useEffect(() => {
    api.get("/api/metrics").then((res) => setM(res.data));
  }, []);

  if (!m) return <p className="text-muted">불러오는 중…</p>;
  if (!m.ready) return <p className="text-muted">아직 학습 결과(metrics.json)가 없어요.</p>;

  // G5: 예측 시간별 MAE (B1 · B3 · MLP · LSTM · 최종 앙상블). 키 이름은 노트북 02의 metrics.json과 같음
  const hm = m.horizon_mae;
  const rows = hm["앙상블 (MLP + B3)"].map((v, i) => ({
    h: i + 1, ens: v, b1: hm["B1 지금 값 유지"][i], b3: hm["B3 그래디언트 부스팅"][i],
    mlp: hm["MLP"][i], lstm: hm["LSTM"][i],
  }));

  return (
    <section>
      <h1 className="text-2xl font-black">모델 성능</h1>
      <div className="mt-6 grid grid-cols-2 gap-3">
        <div className="rounded-xl border border-line bg-surface p-4">
          <p className="text-sm text-muted">테스트 MAE</p>
          <p className="text-3xl font-black">{m.test_mae.toFixed(2)} <span className="text-sm font-normal">㎍/㎥</span></p>
        </div>
        <div className="rounded-xl border border-line bg-surface p-4">
          <p className="text-sm text-muted">기준(B*) 대비 개선율 평균</p>
          <p className="text-3xl font-black">{(m.improvement_mean * 100).toFixed(1)}%</p>
        </div>
      </div>
      <h2 className="mt-8 font-bold">예측 시간별 MAE</h2>
      <div className="mt-2 h-72 rounded-xl border border-line bg-surface p-4">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
            <XAxis dataKey="h" unit="h" fontSize={12} />
            <YAxis unit="㎍" fontSize={12} />
            <Tooltip />
            <Legend />
            <Line name="B1 지금 값 유지" dataKey="b1" stroke="#9CA3AF" dot={false} />
            <Line name="LSTM" dataKey="lstm" stroke="#D1D5DB" dot={false} />
            <Line name="MLP" dataKey="mlp" stroke="#93C5FD" dot={false} />
            <Line name="B3 그래디언트 부스팅" dataKey="b3" stroke="#FCD34D" dot={false} />
            <Line name="최종: MLP + B3 앙상블" dataKey="ens" stroke="#2563EB" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      {/* TODO: G3 학습 곡선, G6 모델 비교 막대, G7 등급 혼동행렬 */}
    </section>
  );
}
