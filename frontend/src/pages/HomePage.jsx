import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import api from "../api";
import { whenLabel } from "../advice.js";
import Loading from "../components/Loading.jsx";
import SeoulMap, { MAP_FILL } from "../components/SeoulMap.jsx";
import { GradeBadge } from "../grade.jsx";

const GRADES = [
  { name: "좋음", range: "0~15" },
  { name: "보통", range: "16~35" },
  { name: "나쁨", range: "36~75" },
  { name: "매우나쁨", range: "76~" },
];
const MODES = [["now", "지금"], ["play", "24시간 재생"], ["tomorrow", "내일 최고"]];
const STEP_MS = 800; // 재생할 때 한 시간이 넘어가는 간격

// 앞으로 24시간 재생 막대: ▶/⏸ + 슬라이더 + 지금 보고 있는 시각
function PlayBar({ times, step, setStep, playing, setPlaying }) {
  return (
    <div className="mb-4 flex items-center gap-3 rounded-xl bg-surface/80 p-3">
      <button aria-label={playing ? "멈춤" : "재생"}
        onClick={() => { if (!playing && step >= times.length) setStep(0); setPlaying(!playing); }}
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-ink text-white hover:bg-ink/80">
        {playing ? "❚❚" : "▶"}
      </button>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between">
          <p className="font-black">{step === 0 ? "지금 (측정값)" : `${whenLabel(times[step - 1])} 예보`}</p>
          <p className="text-xs text-muted">{step === 0 ? "" : `+${step}시간`}</p>
        </div>
        <input type="range" min={0} max={times.length} value={step} className="mt-1 w-full accent-ink"
          aria-label="몇 시간 뒤" onChange={(e) => { setPlaying(false); setStep(Number(e.target.value)); }} />
      </div>
    </div>
  );
}

// 홈: 서울 구 지도 (색 = 등급, 마우스 올리면 말풍선, 누르면 구별 예보)
export default function HomePage() {
  const [data, setData] = useState(null);
  const [all, setAll] = useState(null); // 25개 구 × 24시간 예보 (재생용)
  const [error, setError] = useState(null);
  const [mode, setMode] = useState("now");
  const [step, setStep] = useState(0); // 재생 위치: 0 = 지금, 1~24 = 몇 시간 뒤
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    api.get("/api/districts").then((res) => setData(res.data)).catch(() => setError("서버에 연결할 수 없어요"));
    api.get("/api/forecast-all").then((res) => setAll(res.data)).catch(() => {});
  }, []);

  // 재생: STEP_MS마다 한 시간씩, 끝(24시간 뒤)에 닿으면 멈춤
  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => setStep((s) => Math.min(s + 1, 24)), STEP_MS);
    return () => clearInterval(id);
  }, [playing]);
  useEffect(() => {
    if (playing && step >= 24) setPlaying(false);
  }, [playing, step]);

  const changeMode = (m) => {
    setMode(m);
    if (m === "play") { setStep(0); setPlaying(true); } else setPlaying(false);
  };

  // 지금 모드에 맞는 칸 값 { 구: { value, grade } }
  const cells = useMemo(() => {
    if (!data) return {};
    const out = {};
    for (const d of data.districts) {
      if (mode === "tomorrow") out[d.district] = { value: d.tomorrow_peak, grade: d.tomorrow_grade };
      else if (mode === "play" && step > 0) {
        const c = all?.districts?.[d.district]?.[step - 1];
        out[d.district] = { value: c?.pm25 ?? null, grade: c?.grade ?? null };
      } else out[d.district] = { value: d.pm25, grade: d.grade };
    }
    return out;
  }, [data, all, mode, step]);

  if (error) return <p className="text-verybad">{error}</p>;
  if (!data) return <Loading />;

  const ranked = Object.entries(cells).filter(([, c]) => c.value != null).sort((a, b) => b[1].value - a[1].value);
  const avg = ranked.length ? ranked.reduce((s, [, c]) => s + c.value, 0) / ranked.length : null;
  const badCount = ranked.filter(([, c]) => ["나쁨", "매우나쁨"].includes(c.grade)).length;
  const canPlay = all?.times?.length === 24;
  const title = mode === "now" ? "지금 서울 초미세먼지"
    : mode === "tomorrow" ? "내일 서울 초미세먼지 (하루 중 최고 예측)" : "앞으로 24시간 서울 초미세먼지";

  return (
    <section>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black">{title}</h1>
          <p className="mt-1 text-sm text-muted">
            마지막 측정 {data.updated_at ? new Date(data.updated_at).toLocaleString("ko-KR") : "없음"} · 매시간 갱신
          </p>
          {mode === "tomorrow" && (
            <p className="mt-1 text-xs text-muted">
              하루 중 <b className="text-ink">가장 높은 시간</b>의 예측이에요. 에어코리아 공식 예보는 <b className="text-ink">하루 평균</b>이라 등급이 다를 수 있어요.
            </p>
          )}
        </div>
        <div className="flex rounded-full border border-line bg-surface p-1 text-sm" role="tablist">
          {MODES.map(([m, label]) => (
            <button key={m} role="tab" aria-selected={mode === m} onClick={() => changeMode(m)}
              disabled={m === "play" && !canPlay}
              className={`rounded-full px-4 py-1.5 font-bold transition disabled:opacity-40 ${mode === m ? "bg-ink text-white" : "text-muted hover:text-ink"}`}>
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_260px]">
        <div className="rounded-2xl border border-line bg-gradient-to-b from-sky-50 to-surface p-4 sm:p-6">
          {mode === "play" && canPlay && (
            <PlayBar times={all.times} step={step} setStep={setStep} playing={playing} setPlaying={setPlaying} />
          )}
          <SeoulMap districts={data.districts} cells={cells}
            cellLabel={mode === "play" && step > 0 ? `${whenLabel(all.times[step - 1])} 예보` : null} />
          <ul className="mt-4 flex flex-wrap justify-center gap-x-4 gap-y-2 text-xs text-muted">
            {GRADES.map((g) => (
              <li key={g.name} className="flex items-center gap-1.5">
                <span className="h-3 w-3 rounded" style={{ background: MAP_FILL[g.name] }} />
                <b className="text-ink">{g.name}</b> {g.range}
              </li>
            ))}
            <li className="flex items-center gap-1.5"><span className="h-3 w-3 rounded bg-line" /> 자료 없음</li>
            <li>단위 ㎍/㎥</li>
          </ul>
        </div>

        <aside className="space-y-4">
          <div className="rounded-2xl border border-line bg-surface p-4">
            <p className="text-sm text-muted">서울 평균{mode === "play" && step > 0 ? ` · ${whenLabel(all.times[step - 1])}` : ""}</p>
            <p className="mt-1 text-3xl font-black">
              {avg != null ? Math.round(avg) : "–"}<span className="ml-1 text-sm font-normal text-muted">㎍/㎥</span>
            </p>
            <p className="mt-2 text-sm">
              나쁨 이상 <b className={badCount ? "text-bad" : ""}>{badCount}개 구</b> / 25개 구
            </p>
          </div>
          <div className="rounded-2xl border border-line bg-surface p-4">
            <p className="text-sm text-muted">높은 순</p>
            <ol className="mt-2 space-y-1.5">
              {ranked.slice(0, 5).map(([name, c], i) => (
                <li key={name}>
                  <Link to={`/district/${name}`} className="flex items-center justify-between rounded-lg px-2 py-1 hover:bg-page">
                    <span className="text-sm"><span className="mr-2 text-muted">{i + 1}</span>{name}</span>
                    <span className="flex items-center gap-1.5 text-sm">
                      <b>{Math.round(c.value)}</b><GradeBadge grade={c.grade} />
                    </span>
                  </Link>
                </li>
              ))}
            </ol>
          </div>
          <p className="text-xs leading-relaxed text-muted">
            구를 누르면 지난 24시간 실제값과 앞으로 24시간 예보를 볼 수 있어요.
            예보는 지난 72시간 측정값과 기상청 날씨 예보를 함께 보는 AI 모델이 매시간 새로 만들어요.
          </p>
        </aside>
      </div>
    </section>
  );
}
