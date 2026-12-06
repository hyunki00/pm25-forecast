import { MAP_FILL } from "../components/SeoulMap.jsx";

// 알아두기: 서비스 소개 · 작동 방식 · 등급 기준 · 한계 · 데이터 출처
const GRADES = [["좋음", "0~15"], ["보통", "16~35"], ["나쁨", "36~75"], ["매우나쁨", "76 이상"]];

const STEPS = [
  ["매시 20분", "수집", "에어코리아에서 서울 25개 구와 서쪽 측정소(백령도 · 연희)의 PM2.5, 기상청에서 날씨를 받아요. 빠진 시간이 있으면 한 달치까지 다시 받아 채워요."],
  ["바로 이어서", "예측", "구마다 지난 72시간(미세먼지 · 날씨 · 시각 · 서쪽 값 15가지)과 기상청이 예보한 앞으로 24시간 바람 · 비 · 기온을 보고 앞으로 24시간을 예측해요. 모델은 MLP 신경망과 그래디언트 부스팅의 평균(앙상블)이에요."],
  ["시간이 지나면", "채점", "예측한 시각의 실제값이 들어오면 오차를 채워 '예보 성적표'에 쌓아요."],
];

const SOURCES = [
  ["한국환경공단 에어코리아", "대기오염 실시간 · 최종확정 측정자료, 대기질 예보", "https://www.airkorea.or.kr"],
  ["기상청", "초단기실황 · 단기예보 · 종관기상관측(ASOS) 시간자료", "https://data.kma.go.kr"],
  ["서울 열린데이터광장", "서울시 행정구역 경계 (지도)", "https://data.seoul.go.kr"],
];

export default function AboutPage() {
  return (
    <section className="max-w-3xl space-y-8">
      <div>
        <h1 className="text-2xl font-black">알아두기</h1>
        <p className="mt-2 leading-relaxed">
          <b>에어캐스트 서울</b>은 서울 25개 구의 앞으로 24시간 초미세먼지(PM2.5)를 매시간 예측하는 개인 프로젝트예요.
          과거 8년 치 측정값과 날씨로 학습한 모델이, 지금 값을 그대로 이어 쓰는 것보다 얼마나 더 잘 맞히는지를
          실제 운영 데이터로 계속 채점해요.
        </p>
      </div>

      <div className="rounded-2xl border border-bad bg-surface p-4 text-sm leading-relaxed">
        이 서비스는 <b>학습용 프로젝트</b>이며 공식 예보가 아니에요. 건강과 관련된 판단은{" "}
        <a className="text-accent underline" href="https://www.airkorea.or.kr" target="_blank" rel="noreferrer">에어코리아</a>{" "}
        공식 예보를 확인하세요.
      </div>

      <div>
        <h2 className="text-lg font-black">어떻게 동작하나요</h2>
        <ol className="mt-3 space-y-3">
          {STEPS.map(([when, name, desc], i) => (
            <li key={name} className="flex gap-4 rounded-2xl border border-line bg-surface p-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-ink font-black text-white">{i + 1}</span>
              <div>
                <p className="font-bold">{name} <span className="ml-1 text-xs font-normal text-muted">{when}</span></p>
                <p className="mt-1 text-sm text-ink/80">{desc}</p>
              </div>
            </li>
          ))}
        </ol>
        <p className="mt-3 text-xs text-muted">
          GitHub Actions(매시간 배치) · Supabase PostgreSQL · FastAPI · React · PyTorch · scikit-learn
        </p>
      </div>

      <div>
        <h2 className="text-lg font-black">초미세먼지 등급 (㎍/㎥)</h2>
        <ul className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {GRADES.map(([g, r]) => (
            <li key={g} className="rounded-xl p-3 text-center" style={{ background: MAP_FILL[g] }}>
              <p className="font-black">{g}</p><p className="text-sm">{r}</p>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-muted">환경부 예보 등급 기준. 측정값은 정수로 발표되므로 반올림한 값으로 등급을 정해요.</p>
      </div>

      <div>
        <h2 className="text-lg font-black">알고 보면 좋은 한계</h2>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
          <li>갑자기 치솟는 고농도는 낮게 예측하는 경향이 있어요. 테스트에서 실제 '나쁨 이상' 중 약 51%를 '나쁨 이상'으로 맞혔어요.</li>
          <li>측정소가 점검 중인 구는 서울 다른 구들의 평균으로 채워 예측하고 '추정'으로 표시해요.</li>
          <li>날씨는 서울 한 지점의 관측 · 예보를 모든 구에 똑같이 써요. 기상청 예보가 빗나가면 미세먼지 예보도 함께 빗나갈 수 있어요. 그래서 학습할 때 날씨에 일부러 오차를 섞어, 예보를 너무 믿지 않도록 했어요.</li>
          <li>모델은 2018~2023년 자료로 한 번 학습한 뒤 고정돼 있어요. 시간이 지난다고 저절로 좋아지지는 않고, 날씨에 따라 성적이 오르내려요.</li>
          <li>실시간 측정값은 나중에 검증을 거쳐 일부 바뀔 수 있어요 (학습에는 최종확정 자료를 썼어요).</li>
        </ul>
      </div>

      <div>
        <h2 className="text-lg font-black">데이터 출처</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {SOURCES.map(([name, what, url]) => (
            <li key={name}>
              <a className="font-bold text-accent underline" href={url} target="_blank" rel="noreferrer">{name}</a>
              <span className="text-muted"> · {what}</span>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-muted">공공데이터는 공공누리 이용 조건에 따라 출처를 밝히고 사용해요.</p>
      </div>

      <div className="text-sm">
        <a className="font-bold text-accent underline" href="https://github.com/hyunki00/pm25-forecast" target="_blank" rel="noreferrer">
          GitHub 저장소 · 개발 일지
        </a>
      </div>
    </section>
  );
}
