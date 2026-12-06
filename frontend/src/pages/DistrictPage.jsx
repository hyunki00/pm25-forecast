import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../api";
import Loading from "../components/Loading.jsx";
import { makeAdvice, whenLabel } from "../advice.js";
import { MAP_FILL } from "../components/SeoulMap.jsx";
import { GRADE_COLOR, GradeBadge } from "../grade.jsx";

// 그래프 등급 색 띠 (PM2.5 기준값은 backend config의 GRADES와 같게)
const BANDS = [
  { y1: 0, y2: 15, fill: GRADE_COLOR.좋음 },
  { y1: 15, y2: 35, fill: GRADE_COLOR.보통 },
  { y1: 35, y2: 75, fill: GRADE_COLOR.나쁨 },
  { y1: 75, y2: 500, fill: GRADE_COLOR.매우나쁨 },
];

const hourLabel = (t) => new Date(t).toLocaleString("ko-KR", { day: "numeric", hour: "numeric" });

const STRIP_LEGEND = [["좋음", "0~15"], ["보통", "16~35"], ["나쁨", "36~75"], ["매우나쁨", "76~"]];

// 앞으로 24시간을 등급 색 칸 24개로 (한눈에 '언제 나쁜지')
function GradeStrip({ forecast }) {
  return (
    <div>
      <div className="flex overflow-hidden rounded-lg">
        {forecast.map((f) => (
          <div key={f.time} className="h-8 flex-1 border-r border-white/60 last:border-r-0"
            style={{ background: MAP_FILL[f.grade] }}
            title={`${whenLabel(f.time)} · ${Math.round(f.pm25)}㎍/㎥ · ${f.grade}`} />
        ))}
      </div>
      {/* 3시간마다 시각 표시 */}
      <div className="mt-1 flex text-[11px] text-muted">
        {forecast.map((f, i) => (
          <div key={f.time} className="flex-1 text-left">
            {i % 3 === 0 ? `${new Date(f.time).getHours()}시` : ""}
          </div>
        ))}
      </div>
      {/* 색 범례 (지도와 같은 색) */}
      <ul className="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-muted">
        {STRIP_LEGEND.map(([g, r]) => (
          <li key={g} className="flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: MAP_FILL[g] }} />
            <b className="font-semibold text-ink">{g}</b> {r}
          </li>
        ))}
        <li>㎍/㎥</li>
      </ul>
    </div>
  );
}

export default function DistrictPage() {
  const { name } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setData(null);
    api.get(`/api/forecast/${name}`).then((res) => setData(res.data)).catch(() => setError("예보를 불러오지 못했어요"));
  }, [name]);

  if (error) return <p className="text-verybad">{error}</p>;
  if (!data) return <Loading />;

  const now = data.actual.filter((a) => a.pm25 != null).at(-1);
  const advice = makeAdvice(data.forecast);

  // 실제값과 예측값을 한 시간축에 (시각마다 한 줄). 마지막 실제값을 예측선의 시작점으로도 넣어 두 선을 이어 줌
  const byTime = new Map();
  const put = (time, key, v) => byTime.set(time, { ...(byTime.get(time) ?? { time }), [key]: v });
  data.actual.forEach((a) => put(a.time, "actual", a.pm25));
  if (now) put(now.time, "forecast", now.pm25);
  data.forecast.forEach((f) => put(f.time, "forecast", f.pm25));
  const rows = [...byTime.values()].sort((a, b) => new Date(a.time) - new Date(b.time));
  const yMax = Math.max(40, ...rows.map((r) => r.actual ?? r.forecast ?? 0)) * 1.15;

  return (
    <section>
      <Link to="/" className="text-sm text-muted hover:text-ink">← 서울 지도</Link>
      <div className="mt-2 flex flex-wrap items-end gap-x-4 gap-y-2">
        <h1 className="text-2xl font-black">{name} 24시간 예보</h1>
        {now && (
          <p className="flex items-center gap-2 text-sm">
            지금 <b className="text-lg">{Math.round(now.pm25)}</b>㎍/㎥ <GradeBadge grade={gradeOfNow(now.pm25)} />
          </p>
        )}
      </div>
      <p className="mt-1 text-sm text-muted">
        {data.issued_at ? `예보 만든 시각 ${new Date(data.issued_at).toLocaleString("ko-KR")}` : "아직 예보가 없어요"}
        {data.estimated && " · 측정소 점검 중이라 서울 평균으로 추정한 예보예요"}
      </p>

      {advice && (
        <>
          {/* 행동 안내 */}
          <div className="mt-6 rounded-2xl border-l-4 bg-surface p-5"
            style={{ borderLeftColor: GRADE_COLOR[advice.tone] ?? "#E5E7EB" }}>
            <p className="text-lg font-black">{advice.title}</p>
            <ul className="mt-2 space-y-1 text-sm text-ink/80">
              {advice.lines.map((l) => <li key={l}>· {l}</li>)}
            </ul>
          </div>

          {/* 등급 띠 */}
          <div className="mt-4 rounded-2xl border border-line bg-surface p-5">
            <p className="mb-3 text-sm font-bold">앞으로 24시간 등급</p>
            <GradeStrip forecast={data.forecast} />
          </div>
        </>
      )}

      {/* 실제 + 예측 그래프 */}
      <div className="mt-4 h-80 rounded-2xl border border-line bg-surface p-4">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows}>
            {BANDS.map((b) => <ReferenceArea key={b.y1} y1={b.y1} y2={Math.min(b.y2, yMax)} fill={b.fill} fillOpacity={0.07} ifOverflow="hidden" />)}
            <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
            <XAxis dataKey="time" tickFormatter={hourLabel} minTickGap={24} fontSize={12} />
            <YAxis unit="㎍" fontSize={12} domain={[0, Math.ceil(yMax / 10) * 10]} />
            {now && <ReferenceLine x={now.time} stroke="#9CA3AF" strokeDasharray="2 2" label={{ value: "지금", fontSize: 11, fill: "#6B7280", position: "insideTopLeft" }} />}
            <Tooltip labelFormatter={(t) => whenLabel(t)} formatter={(v) => `${Math.round(v)}㎍/㎥`} />
            <Legend />
            <Line name="실제" dataKey="actual" stroke="#1F2328" dot={false} strokeWidth={2} connectNulls />
            <Line name="예측" dataKey="forecast" stroke="#2563EB" strokeDasharray="6 4" dot={false} strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

// 지금 값의 등급 (백엔드 to_grade와 같은 기준: 반올림 후 15/35/75)
function gradeOfNow(v) {
  const x = Math.round(v);
  return x <= 15 ? "좋음" : x <= 35 ? "보통" : x <= 75 ? "나쁨" : "매우나쁨";
}
