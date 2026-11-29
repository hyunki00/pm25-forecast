// 알아두기: 등급 기준 · 데이터 출처 · 책임 범위
const GRADES = [
  ["좋음", "0~15"], ["보통", "16~35"], ["나쁨", "36~75"], ["매우나쁨", "76 이상"],
];

export default function AboutPage() {
  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-black">알아두기</h1>
      <div className="rounded-xl border border-bad bg-surface p-4 text-sm">
        이 서비스는 <b>학습용 프로젝트</b>이며 공식 예보가 아닙니다. 건강과 관련된 판단은{" "}
        <a className="text-accent underline" href="https://www.airkorea.or.kr" target="_blank" rel="noreferrer">에어코리아</a>{" "}
        공식 예보를 확인하세요.
      </div>
      <div>
        <h2 className="font-bold">초미세먼지(PM2.5) 등급 (㎍/㎥)</h2>
        <ul className="mt-2 text-sm">
          {GRADES.map(([g, r]) => <li key={g}>{g} · {r}</li>)}
        </ul>
      </div>
      <div>
        <h2 className="font-bold">데이터 출처</h2>
        <p className="mt-2 text-sm text-muted">한국환경공단 에어코리아 대기오염정보, 기상청 관측자료</p>
      </div>
    </section>
  );
}
