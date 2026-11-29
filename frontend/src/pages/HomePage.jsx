import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../api";
import { GradeBadge } from "../grade.jsx";

// TODO(3주차 후반): 카드 목록 → 서울 구 경계 GeoJSON 지도로 바꾸기
export default function HomePage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.get("/api/districts").then((res) => setData(res.data)).catch(() => setError("서버에 연결할 수 없어요"));
  }, []);

  if (error) return <p className="text-verybad">{error}</p>;
  if (!data) return <p className="text-muted">불러오는 중…</p>;

  return (
    <section>
      <h1 className="text-2xl font-black">지금 서울 초미세먼지</h1>
      <p className="mt-1 text-sm text-muted">
        마지막 측정 {data.updated_at ? new Date(data.updated_at).toLocaleString("ko-KR") : "없음"}
      </p>
      <ul className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5">
        {data.districts.map((d) => (
          <li key={d.district}>
            <Link to={`/district/${d.district}`}
              className="block rounded-xl border border-line bg-surface p-4 hover:border-accent">
              <p className="font-bold">{d.district}</p>
              <p className="mt-1 text-2xl font-black">{d.pm25 != null ? Math.round(d.pm25) : "–"}
                <span className="ml-1 text-xs font-normal text-muted">㎍/㎥</span></p>
              <div className="mt-2 flex items-center gap-1 text-xs text-muted">
                지금 <GradeBadge grade={d.grade} />
              </div>
              <div className="mt-1 flex items-center gap-1 text-xs text-muted">
                내일 최고 <GradeBadge grade={d.tomorrow_grade} />
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
