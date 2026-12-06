import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../api";
import Loading from "../components/Loading.jsx";

const pct = (v, d = 1) => (v == null ? "–" : `${(v * 100).toFixed(d)}%`);
const FINAL = "최종: 앙상블 + 날씨";     // metrics.json의 최종 모델 이름 (노트북 02)
const PREV = "앙상블 (MLP + B3)";       // 날씨 넣기 전 (E6)

// 모델 실험 기록 (docs/devlog 12/2 ~ 12/5). 검증(2024) 개선율, 기준 = 지금 값 유지(B1). E11은 완벽한 날씨 · 오차 있는 날씨
const EXPERIMENTS = [
  ["E0", "기본 LSTM", "4.1%*", "1시간 뒤 −63%: 숫자를 처음부터 새로 맞히느라 '지금 값'보다 못함"],
  ["E1", "잔차 예측 (지금 값 + 변화량)", "9.2%", "짧은 시간대 문제 해결 (1시간 뒤 −1%)"],
  ["E4", "손실 함수 MSE → MAE", "10.8%", "평가 기준과 같은 손실로 바꾸자 전 시간대 0% 이상"],
  ["E5", "과적합 억제 (dropout · weight decay · lr↓)", "11.2%", "효과 작음 → 모델 설정보다 '입력 정보'가 한계"],
  ["E6", "서쪽 측정소(백령도 · 연희) 입력", "12.8% ± 0.3", "가장 큰 개선. 12시간 이후 +15~17%"],
  ["E7", "서쪽 두 곳을 따로", "10.0%", "빈칸 때문에 학습 창이 줄어 오히려 하락 → 평균 유지"],
  ["E8", "서울 25개 구 평균 추가", "12.7%", "차이 없음 → 빼서 단순하게"],
  ["비교", "B3 그래디언트 부스팅 · MLP", "16.1% · 13.9%", "같은 입력이면 순서를 읽는 LSTM보다 단순한 모델이 나음"],
  ["앙상블", "MLP + B3 앙상블", "16.6%", "딥러닝(MLP)을 포함하면서 성능 최고"],
  ["E10", "앞으로 24시간 날씨(기상청 단기예보)", "27.1%", "가장 큰 개선. 날씨 예보에 오차를 넣으면 22.8%"],
  ["E11", "학습 때 날씨에 일부러 오차 섞기", "25.3% · 23.6%", "완벽한 날씨에선 조금 낮지만, 오차 있는 날씨 · 예보가 크게 빗나간 날에 더 강함 (헛경보 43.5 → 37.4%) → 최종 모델"],
];

function Card({ title, sub, children }) {
  return (
    <div className="min-w-0 rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <p className="font-bold">{title}</p>
      {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
      <div className="mt-3">{children}</div>
    </div>
  );
}

function Kpi({ label, value, sub }) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-2xl font-black">{value}</p>
      {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
    </div>
  );
}

// G7 등급 혼동행렬: 칸 색 = 실제 등급별(가로줄) 비율
function Confusion({ labels, matrix }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[420px] text-center text-sm">
        <thead>
          <tr className="text-xs text-muted">
            <th className="p-2 text-left">실제 ↓ · 예측 →</th>
            {labels.map((l) => <th key={l} className="p-2">{l}</th>)}
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, i) => {
            const total = row.reduce((a, b) => a + b, 0) || 1;
            return (
              <tr key={labels[i]}>
                <td className="p-2 text-left font-bold">{labels[i]}</td>
                {row.map((v, j) => {
                  const r = v / total;
                  return (
                    <td key={j} className="p-1">
                      <div className={`rounded-lg px-2 py-2 ${i === j ? "font-black" : ""}`}
                        style={{ background: `rgba(37, 99, 235, ${0.08 + r * 0.8})`, color: r > 0.45 ? "white" : "#1F2328" }}>
                        {pct(r, 0)}
                      </div>
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// 모델 성능: 노트북 02가 만든 artifacts/metrics.json (테스트 2025)
export default function DashboardPage() {
  const [m, setM] = useState(null);

  useEffect(() => {
    api.get("/api/metrics").then((res) => setM(res.data));
  }, []);

  if (!m) return <Loading />;
  if (!m.ready) return <p className="text-muted">아직 학습 결과(metrics.json)가 없어요.</p>;

  const hm = m.horizon_mae;
  const b1Mean = hm["B1 지금 값 유지"].reduce((a, b) => a + b, 0) / 24;
  const horizonRows = hm[FINAL].map((v, i) => ({
    h: i + 1, ens: v, b1: hm["B1 지금 값 유지"][i], b3: hm["B3 그래디언트 부스팅"][i],
    mlp: hm["MLP"][i], lstm: hm["LSTM"][i], prev: hm[PREV][i], imp: m.improvement_by_horizon[i],
  }));
  const models = m.model_table.filter((r) => !r.model.startsWith("B2"));
  // 학습 곡선: 모델마다 바퀴 수가 달라서 가장 긴 것에 맞춰 한 표로
  const lc = m.learning_curve;
  const curve = Array.from({ length: Math.max(...Object.values(lc).map((a) => a.length)) }, (_, e) => ({
    epoch: e, lstm: lc.lstm?.[e], mlp: lc.mlp?.[e], mlpw: lc.mlp_weather?.[e],
  }));

  return (
    <section>
      <h1 className="text-2xl font-black">모델 성능</h1>
      <p className="mt-1 text-sm text-muted">
        {m.model} ({m.version}) · 학습 2018~2023 · 검증 2024 · <b>테스트 2025 (딱 한 번 평가)</b>
      </p>

      <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label="지금 값 유지 대비 개선" value={pct(m.improvement_mean)} sub={`검증 ${pct(m.val_improvement[FINAL])} → 테스트도 그대로`} />
        <Kpi label="평균 오차 (MAE)" value={`${m.test_mae.toFixed(2)}`} sub={`지금 값 유지 ${b1Mean.toFixed(2)} ㎍/㎥`} />
        <Kpi label="등급 적중률" value={pct(m.grade_accuracy)} sub="좋음 · 보통 · 나쁨 · 매우나쁨" />
        <Kpi label="'나쁨 이상' 맞힌 비율" value={pct(m.bad_recall)} sub="고농도는 낮게 예측하는 경향 (한계)" />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="G5 예측 시간별 오차" sub="멀리 볼수록 오차가 커지고, 그만큼 모델이 지금 값 유지보다 더 많이 이김">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={horizonRows}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="h" unit="h" fontSize={12} />
                <YAxis unit="㎍" fontSize={12} />
                <Tooltip formatter={(v) => v.toFixed(2)} labelFormatter={(h) => `${h}시간 뒤`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line name="지금 값 유지" dataKey="b1" stroke="#9CA3AF" dot={false} />
                <Line name="LSTM" dataKey="lstm" stroke="#D1D5DB" dot={false} />
                <Line name="MLP" dataKey="mlp" stroke="#93C5FD" dot={false} />
                <Line name="B3" dataKey="b3" stroke="#FCD34D" dot={false} />
                <Line name="앙상블 (날씨 전)" dataKey="prev" stroke="#60A5FA" strokeDasharray="4 3" dot={false} />
                <Line name="최종: 앙상블 + 날씨" dataKey="ens" stroke="#2563EB" strokeWidth={2.5} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="예측 시간별 개선율 (최종 모델)" sub="멀리 볼수록 '앞으로의 날씨' 덕을 크게 봄">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={horizonRows}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" vertical={false} />
                <XAxis dataKey="h" unit="h" fontSize={12} />
                <YAxis tickFormatter={(v) => `${Math.round(v * 100)}%`} fontSize={12} />
                <Tooltip formatter={(v) => pct(v)} labelFormatter={(h) => `${h}시간 뒤`} />
                <Bar dataKey="imp" name="개선율" radius={[4, 4, 0, 0]}>
                  {horizonRows.map((r) => <Cell key={r.h} fill={r.h >= 12 ? "#2563EB" : "#93C5FD"} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="mt-4">
        <Card title="G6 모델 비교 (테스트 2025)" sub="같은 입력 · 같은 방식(지금 값 + 변화량)으로 맞춰 공정하게 비교">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-sm">
              <thead><tr className="border-b border-line text-left text-muted">
                <th className="p-2">모델</th><th className="p-2">평균 MAE</th><th className="p-2">RMSE</th>
                <th className="p-2">1시간 뒤</th><th className="p-2">12시간 뒤</th><th className="p-2">24시간 뒤</th><th className="p-2">개선율</th>
              </tr></thead>
              <tbody>
                {models.map((r) => (
                  <tr key={r.model} className={`border-b border-line last:border-0 ${r.model === FINAL ? "bg-accent/5 font-bold" : ""}`}>
                    <td className="p-2">{r.model}{r.model === FINAL && " ★"}</td>
                    <td className="p-2">{r["평균 MAE"].toFixed(2)}</td><td className="p-2">{r.RMSE.toFixed(2)}</td>
                    <td className="p-2">{r["1시간 뒤"].toFixed(2)}</td><td className="p-2">{r["12시간 뒤"].toFixed(2)}</td>
                    <td className="p-2">{r["24시간 뒤"].toFixed(2)}</td><td className="p-2">{pct(r["개선율 (시간대별 평균)"])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card title="G7 등급 혼동행렬 (최종 모델)" sub="가로줄 = 실제 등급, 칸 = 그중 몇 %를 그 등급으로 예측했나">
          <Confusion labels={m.grade_confusion.labels} matrix={m.grade_confusion.matrix} />
          <p className="mt-3 text-xs text-muted">실제 '나쁨'을 '보통'으로 낮게 본 경우가 가장 많아요. 갑작스러운 고농도를 따라가기 어려운 것이 이 모델의 한계예요.</p>
        </Card>
        <Card title="G3 학습 곡선 (검증 오차)" sub="몇 바퀴 만에 가장 좋아지고 그 뒤로는 과적합 → 조기 종료로 최고 지점 저장">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={curve}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="epoch" fontSize={12} />
                <YAxis domain={["auto", "auto"]} fontSize={12} />
                <Tooltip formatter={(v) => v.toFixed(3)} labelFormatter={(e) => `${e}바퀴`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line name="LSTM" dataKey="lstm" stroke="#9CA3AF" />
                <Line name="MLP" dataKey="mlp" stroke="#93C5FD" />
                <Line name="MLP + 날씨" dataKey="mlpw" stroke="#2563EB" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="mt-4">
        <Card title="어떻게 여기까지 왔나: 실험 기록" sub="검증(2024) 개선율. * E0만 실수로 테스트에서 계산 (이후 테스트는 마지막에 한 번만)">
          <ol className="space-y-2">
            {EXPERIMENTS.map(([id, what, score, lesson]) => (
              <li key={id} className="grid grid-cols-[3.5rem_1fr_auto] items-start gap-3 rounded-xl bg-page p-3 text-sm sm:grid-cols-[3.5rem_16rem_6rem_1fr]">
                <span className="font-black text-accent">{id}</span>
                <span className="font-bold">{what}</span>
                <span className="text-right font-bold sm:text-left">{score}</span>
                <span className="col-span-3 text-muted sm:col-span-1">{lesson}</span>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </section>
  );
}
