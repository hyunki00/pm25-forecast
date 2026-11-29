import { useEffect, useState } from "react";
import api from "../api";

// 어제 예보 채점: 어제를 대상으로 한 예측 vs 실제, 구별 MAE, 공식 예보 등급
export default function AccuracyPage() {
  const [data, setData] = useState(null);

  useEffect(() => {
    api.get("/api/accuracy").then((res) => setData(res.data));
  }, []);

  if (!data) return <p className="text-muted">불러오는 중…</p>;

  return (
    <section>
      <h1 className="text-2xl font-black">어제 예보 채점</h1>
      <p className="mt-1 text-sm text-muted">
        {data.date} · 공식 예보(서울): {data.official_grade ?? "자료 없음"}
      </p>
      {data.districts.length === 0 ? (
        <p className="mt-6 text-muted">아직 채점할 예측이 없어요. 배치가 하루 이상 돌면 채워져요.</p>
      ) : (
        <table className="mt-6 w-full rounded-xl bg-surface text-sm">
          <thead><tr className="border-b border-line text-left text-muted"><th className="p-3">구</th><th className="p-3">평균 오차 (㎍/㎥)</th><th className="p-3">채점한 예측 수</th></tr></thead>
          <tbody>
            {data.districts.map((d) => (
              <tr key={d.district} className="border-b border-line"><td className="p-3">{d.district}</td><td className="p-3">{d.mae}</td><td className="p-3">{d.n}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
