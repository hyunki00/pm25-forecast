import { useEffect, useState } from "react";
import { Bar, CartesianGrid, ComposedChart, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../api";
import { GradeBadge } from "../grade.jsx";

const pct = (v) => (v == null ? "–" : `${Math.round(v * 100)}%`);
const md = (d) => { const t = new Date(d); return `${t.getMonth() + 1}/${t.getDate()}`; };

function Stat({ label, value, sub }) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-2xl font-black">{value}</p>
      {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
    </div>
  );
}

// 예보 성적표: 운영 중에 쌓인 예측을 실제값으로 채점
export default function AccuracyPage() {
  const [hist, setHist] = useState(null);
  const [day, setDay] = useState(null); // 선택한 날짜 (YYYY-MM-DD)
  const [rep, setRep] = useState(null);

  useEffect(() => {
    api.get("/api/accuracy/history", { params: { days: 14 } }).then((res) => {
      setHist(res.data);
      setDay(res.data.days.at(-1)?.date ?? res.data.until);
    });
  }, []);
  useEffect(() => {
    if (!day) return;
    setRep(null);
    api.get("/api/accuracy", { params: { date: day } }).then((res) => setRep(res.data));
  }, [day]);

  if (!hist) return <p className="text-muted">불러오는 중…</p>;
  if (!hist.days.length) {
    return (
      <section>
        <h1 className="text-2xl font-black">예보 성적표</h1>
        <p className="mt-6 text-muted">아직 채점할 예측이 없어요. 예보한 시각이 지나 실제값이 들어오면 하루 단위로 채워져요.</p>
      </section>
    );
  }

  const s = rep?.summary;
  const dg = rep?.daily_grade;
  const officialHits = hist.days.filter((d) => d.official_grade && d.actual_grade);

  // 운영 누적: 날짜별 평균 오차를 채점 개수(n)로 가중 평균
  const scored = hist.days.filter((d) => d.n && d.mae != null && d.b1_mae != null);
  const totalN = scored.reduce((a, d) => a + d.n, 0);
  const wavg = (k) => scored.reduce((a, d) => a + d[k] * d.n, 0) / totalN;
  const total = totalN ? { mae: wavg("mae"), b1: wavg("b1_mae"), hit: wavg("grade_hit"), days: scored.length } : null;

  return (
    <section>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black">예보 성적표</h1>
          <p className="mt-1 text-sm text-muted">실제 운영 중에 만든 예보를 다음 날 실제값으로 채점해요</p>
        </div>
        <select value={day ?? ""} onChange={(e) => setDay(e.target.value)}
          className="rounded-lg border border-line bg-surface px-3 py-2 text-sm" aria-label="채점할 날짜">
          {[...hist.days].reverse().map((d) => <option key={d.date} value={d.date}>{d.date}</option>)}
        </select>
      </div>

      {/* 운영 누적 (최근 14일) */}
      {total && (
        <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-2 rounded-2xl bg-ink p-4 text-white">
          <p className="text-sm text-white/70">최근 {total.days}일 누적 · {totalN.toLocaleString()}개 예측</p>
          <p className="text-sm">평균 오차 <b className="text-lg">{total.mae.toFixed(2)}</b> <span className="text-white/60">(지금 값 유지 {total.b1.toFixed(2)})</span></p>
          <p className="text-sm">지금 값 유지 대비 <b className="text-lg">{pct(1 - total.mae / total.b1)}</b> 개선</p>
          <p className="text-sm">등급 적중률 <b className="text-lg">{pct(total.hit)}</b></p>
        </div>
      )}

      {!rep ? <p className="mt-6 text-muted">불러오는 중…</p> : (
        <>
          {/* 그날 요약 */}
          <p className="mt-6 text-sm font-bold">{day} 하루</p>
          <div className="mt-2 grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="평균 오차" value={s ? `${s.mae} ㎍/㎥` : "–"} sub={s?.b1_mae && `지금 값 유지는 ${s.b1_mae}`} />
            <Stat label="지금 값 유지 대비 개선" value={pct(s?.improvement)} sub="오차가 줄어든 비율" />
            <Stat label="등급 적중률" value={pct(s?.grade_hit)} sub="좋음 · 보통 · 나쁨 · 매우나쁨" />
            <Stat label="채점한 예측" value={s ? `${s.n.toLocaleString()}개` : "–"} sub="25개 구 × 시각 × 예측 시간" />
          </div>

          {/* 서울 하루 평균 등급: 실제 / 우리 / 공식 */}
          {dg && (
            <div className="mt-4 rounded-2xl border border-line bg-surface p-5">
              <p className="text-sm font-bold">서울 하루 평균 등급</p>
              <div className="mt-3 grid grid-cols-3 gap-3 text-center text-sm">
                {[["실제", dg.actual, dg.actual_mean], ["에어캐스트 (전날 예보)", dg.ours, dg.ours_mean], ["에어코리아 공식 예보", dg.official, null]].map(([label, g, v]) => (
                  <div key={label} className="rounded-xl bg-page p-3">
                    <p className="text-xs text-muted">{label}</p>
                    <div className="mt-2"><GradeBadge grade={g} /></div>
                    {v != null && <p className="mt-1 text-xs text-muted">{v} ㎍/㎥</p>}
                    {label !== "실제" && g && dg.actual && (
                      <p className={`mt-1 text-xs font-bold ${g === dg.actual ? "text-normal" : "text-verybad"}`}>{g === dg.actual ? "맞음" : "틀림"}</p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 시간별: 실제 vs 전날 예보 vs 지금 값 유지 */}
          {rep.hourly.length > 0 && (
            <div className="mt-4 rounded-2xl border border-line bg-surface p-4">
              <p className="px-1 text-sm font-bold">시간별 서울 평균: 실제 vs 전날 예보</p>
              <p className="px-1 text-xs text-muted">
                전날 예보 = {rep.issued_at ? new Date(rep.issued_at).toLocaleString("ko-KR") : ""}에 만든 예보 (그날 0시 전 마지막 예보)
              </p>
              <div className="mt-2 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={rep.hourly}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                    <XAxis dataKey="time" tickFormatter={(t) => `${new Date(t).getHours()}시`} fontSize={12} minTickGap={16} />
                    <YAxis unit="㎍" fontSize={12} />
                    <Tooltip labelFormatter={(t) => `${new Date(t).getHours()}시`} formatter={(v) => `${v}㎍/㎥`} />
                    <Legend />
                    <Line name="실제" dataKey="actual" stroke="#1F2328" strokeWidth={2} dot={false} />
                    <Line name="에어캐스트 예보" dataKey="forecast" stroke="#2563EB" strokeWidth={2} strokeDasharray="6 4" dot={false} />
                    <Line name="지금 값 유지" dataKey="b1" stroke="#9CA3AF" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </>
      )}

      {/* 정확도 추이 (최근 14일) */}
      <div className="mt-4 rounded-2xl border border-line bg-surface p-4">
        <p className="px-1 text-sm font-bold">최근 {hist.days.length}일 정확도 추이</p>
        <div className="mt-2 h-64">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={hist.days}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
              <XAxis dataKey="date" tickFormatter={md} fontSize={12} />
              <YAxis yAxisId="mae" unit="㎍" fontSize={12} />
              <YAxis yAxisId="pct" orientation="right" domain={[0, 1]} tickFormatter={(v) => `${Math.round(v * 100)}%`} fontSize={12} />
              <Tooltip labelFormatter={md}
                formatter={(v, name) => (name === "등급 적중률" ? pct(v) : `${v}㎍/㎥`)} />
              <Legend />
              <Bar yAxisId="mae" name="에어캐스트 오차" dataKey="mae" fill="#2563EB" radius={[4, 4, 0, 0]} />
              <Bar yAxisId="mae" name="지금 값 유지 오차" dataKey="b1_mae" fill="#D1D5DB" radius={[4, 4, 0, 0]} />
              <Line yAxisId="pct" name="등급 적중률" dataKey="grade_hit" stroke="#22A06B" strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        {officialHits.length > 0 && (
          <p className="mt-2 px-1 text-sm">
            서울 하루 평균 등급 맞힌 날 · 에어캐스트 <b>{officialHits.filter((d) => d.our_grade === d.actual_grade).length}</b>일,
            공식 예보 <b>{officialHits.filter((d) => d.official_grade === d.actual_grade).length}</b>일 / {officialHits.length}일
          </p>
        )}
      </div>

      {/* 구별 오차 */}
      {rep?.districts?.length > 0 && (
        <div className="mt-4 overflow-hidden rounded-2xl border border-line bg-surface">
          <p className="px-4 pt-4 text-sm font-bold">구별 성적 (오차 큰 순)</p>
          <table className="mt-2 w-full text-sm">
            <thead><tr className="border-b border-line text-left text-muted">
              <th className="p-3">구</th><th className="p-3">평균 오차</th><th className="p-3">지금 값 유지</th>
              <th className="p-3">개선</th><th className="p-3">등급 적중</th>
            </tr></thead>
            <tbody>
              {rep.districts.map((d) => (
                <tr key={d.district} className="border-b border-line last:border-0">
                  <td className="p-3 font-bold">{d.district}</td><td className="p-3">{d.mae}</td>
                  <td className="p-3 text-muted">{d.b1_mae ?? "–"}</td><td className="p-3">{pct(d.improvement)}</td>
                  <td className="p-3">{pct(d.grade_hit)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
