import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../api";

// 등급 색 띠 (PM2.5 기준값은 backend config의 GRADES와 같게)
const BANDS = [
  { y1: 0, y2: 15, fill: "#3B82F6" },
  { y1: 15, y2: 35, fill: "#22A06B" },
  { y1: 35, y2: 75, fill: "#F59E0B" },
  { y1: 75, y2: 150, fill: "#DC2626" },
];

const hourLabel = (t) => new Date(t).toLocaleString("ko-KR", { day: "numeric", hour: "numeric" });

export default function DistrictPage() {
  const { name } = useParams();
  const [data, setData] = useState(null);

  useEffect(() => {
    api.get(`/api/forecast/${name}`).then((res) => setData(res.data));
  }, [name]);

  if (!data) return <p className="text-muted">불러오는 중…</p>;

  // 실제값과 예측값을 한 시간축에 합치기
  const rows = [
    ...data.actual.map((a) => ({ time: a.time, actual: a.pm25 })),
    ...data.forecast.map((f) => ({ time: f.time, forecast: f.pm25 })),
  ];

  return (
    <section>
      <h1 className="text-2xl font-black">{name} 24시간 예보</h1>
      <p className="mt-1 text-sm text-muted">
        {data.issued_at ? `예측 시각 ${new Date(data.issued_at).toLocaleString("ko-KR")}` : "아직 예측이 없어요 (모델 학습 전)"}
      </p>
      <div className="mt-6 h-80 rounded-xl border border-line bg-surface p-4">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows}>
            {BANDS.map((b) => <ReferenceArea key={b.y1} y1={b.y1} y2={b.y2} fill={b.fill} fillOpacity={0.08} />)}
            <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
            <XAxis dataKey="time" tickFormatter={hourLabel} minTickGap={24} fontSize={12} />
            <YAxis unit="㎍" fontSize={12} />
            <Tooltip labelFormatter={hourLabel} />
            <Legend />
            <Line name="실제" dataKey="actual" stroke="#1F2328" dot={false} strokeWidth={2} />
            <Line name="예측" dataKey="forecast" stroke="#2563EB" strokeDasharray="6 4" dot={false} strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      {/* TODO: 행동 안내 문구 ("내일 오전 7~10시 나쁨 예상, 출근 시 마스크") */}
    </section>
  );
}
