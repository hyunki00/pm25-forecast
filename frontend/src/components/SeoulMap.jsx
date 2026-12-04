import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { DISTRICT_SHAPES, OUTLINE, VIEWBOX } from "../data/seoulMap.js";
import { GradeBadge } from "../grade.jsx";

// 지도 칸 색: 등급 색(진한 색)을 그대로 칠하면 구 이름이 안 읽혀서 같은 계열의 연한 색을 쓴다
export const MAP_FILL = {
  좋음: "#9CC8FB",
  보통: "#8FD6B2",
  나쁨: "#F8C46A",
  매우나쁨: "#F09191",
};
const NO_DATA = "#E5E7EB";

/**
 * 서울 25개 구 지도.
 * districts: /api/districts의 districts 배열 (말풍선의 지금 · 내일 최고)
 * cells: { 구: { value, grade } } — 칸 색과 숫자를 무엇으로 칠할지 (지금 / 내일 최고 / 재생 중인 시각)
 * cellLabel: 말풍선에 cells 값을 따로 한 줄 보여줄 때의 이름 (예: "오후 3시 예보"). 없으면 생략
 */
export default function SeoulMap({ districts, cells, cellLabel }) {
  const navigate = useNavigate();
  const box = useRef(null);
  const [hover, setHover] = useState(null); // { name, left, right, top, bottom } 마우스가 올라간 구와 그 구의 화면 위치(px)

  const byName = Object.fromEntries(districts.map((d) => [d.district, d]));

  // 말풍선을 '확대된 구'를 가리지 않는 자리에 두려고, 그 구의 테두리 상자를 화면 좌표로 구해 둔다
  const place = (shape, el) => {
    const b = el.getBBox();
    const k = box.current.getBoundingClientRect().width / VIEWBOX[2];
    const [cx, cy] = shape.label;
    const grow = 1.12; // index.css의 map-pop 확대 비율과 같게
    const sx = (x) => (cx + (x - cx) * grow) * k;
    const sy = (y) => (cy + (y - cy) * grow) * k;
    setHover({ name: shape.name, left: sx(b.x), right: sx(b.x + b.width), top: sy(b.y), bottom: sy(b.y + b.height) });
  };

  const d = hover && byName[hover.name];

  return (
    <div ref={box} className="relative">
      <svg viewBox={VIEWBOX.join(" ")} className="h-auto w-full" role="group" aria-label="서울 25개 구 미세먼지 지도">
        {/* 바닥 그림자: 서울 외곽선을 오른쪽 아래로 살짝 밀어서 입체감 */}
        <path d={OUTLINE} transform="translate(7 9)" fill="#C9DDF2" />
        {DISTRICT_SHAPES.map((s) => {
          const grade = cells[s.name]?.grade;
          return (
            <path
              key={s.name}
              d={s.d}
              fill={MAP_FILL[grade] ?? NO_DATA}
              stroke="#FFFFFF"
              strokeWidth={1.5}
              strokeLinejoin="round"
              className="cursor-pointer outline-none transition-[fill,filter] duration-300 hover:brightness-95 focus-visible:brightness-90"
              role="link"
              tabIndex={0}
              aria-label={`${s.name} ${grade ?? "자료 없음"}, 눌러서 자세히`}
              onMouseEnter={(e) => place(s, e.currentTarget)}
              onMouseLeave={() => setHover(null)}
              onFocus={(e) => place(s, e.currentTarget)}
              onBlur={() => setHover(null)}
              onClick={() => navigate(`/district/${s.name}`)}
              onKeyDown={(e) => e.key === "Enter" && navigate(`/district/${s.name}`)}
            />
          );
        })}
        {/* 구 이름 + 숫자 (글자는 클릭을 가로막지 않게 pointer-events 끔) */}
        {DISTRICT_SHAPES.map((s) => {
          const v = cells[s.name]?.value;
          return (
            <text key={s.name} x={s.label[0]} y={s.label[1]} textAnchor="middle" pointerEvents="none"
              className="select-none fill-ink">
              <tspan x={s.label[0]} dy="-0.1em" fontSize="13" fontWeight="700">{s.name}</tspan>
              <tspan x={s.label[0]} dy="1.25em" fontSize="12" fontWeight="500" opacity="0.75">
                {v != null ? Math.round(v) : "–"}
              </tspan>
            </text>
          );
        })}
        {/* 마우스가 올라간 구: 같은 모양을 맨 위에 한 번 더 그려서 구 안쪽 한 점을 중심으로 살짝 확대 + 그림자 */}
        {hover && (() => {
          const s = DISTRICT_SHAPES.find((x) => x.name === hover.name);
          const c = cells[s.name];
          return (
            <g key={s.name} pointerEvents="none" className="map-pop"
              style={{ transformOrigin: `${s.label[0]}px ${s.label[1]}px`, filter: "drop-shadow(0 6px 10px rgba(31,35,40,0.28))" }}>
              <path d={s.d} fill={MAP_FILL[c?.grade] ?? NO_DATA} stroke="#FFFFFF" strokeWidth={2} strokeLinejoin="round" />
              <text x={s.label[0]} y={s.label[1]} textAnchor="middle" className="select-none fill-ink">
                <tspan x={s.label[0]} dy="-0.1em" fontSize="14" fontWeight="800">{s.name}</tspan>
                <tspan x={s.label[0]} dy="1.25em" fontSize="13" fontWeight="600">{c?.value != null ? Math.round(c.value) : "–"}</tspan>
              </text>
            </g>
          );
        })()}
      </svg>

      {/* 말풍선: 확대된 구의 오른쪽(자리가 없으면 왼쪽 · 아래)에 */}
      {d && (
        <div
          className="pointer-events-none absolute z-10 w-64 rounded-xl border border-line bg-surface p-3 text-sm shadow-lg"
          style={tipPosition(hover, box.current)}
        >
          <p className="font-bold">{d.district}</p>
          {cellLabel && (
            <div className="mt-2 flex items-center justify-between rounded-lg bg-page px-2 py-1">
              <span className="text-xs font-bold">{cellLabel}</span>
              <span className="flex items-center gap-1.5">
                <b>{cells[d.district]?.value != null ? Math.round(cells[d.district].value) : "–"}</b>
                <span className="text-xs text-muted">㎍/㎥</span>
                <GradeBadge grade={cells[d.district]?.grade} />
              </span>
            </div>
          )}
          <div className="mt-2 flex items-center justify-between">
            <span className="text-muted">지금</span>
            <span className="flex items-center gap-1.5">
              <b>{d.pm25 != null ? Math.round(d.pm25) : "–"}</b><span className="text-xs text-muted">㎍/㎥</span>
              <GradeBadge grade={d.grade} />
            </span>
          </div>
          <div className="mt-1.5 flex items-center justify-between">
            <span className="text-muted">내일 최고</span>
            <span className="flex items-center gap-1.5">
              <b>{d.tomorrow_peak != null ? Math.round(d.tomorrow_peak) : "–"}</b><span className="text-xs text-muted">㎍/㎥</span>
              <GradeBadge grade={d.tomorrow_grade} />
            </span>
          </div>
          {d.estimated && <p className="mt-2 text-xs text-muted">측정소 점검 중 · 서울 평균으로 추정한 예보</p>}
          <p className="mt-2 text-xs text-accent">눌러서 24시간 예보 보기</p>
        </div>
      )}
    </div>
  );
}

// 말풍선 위치: 구 오른쪽 → 안 되면 왼쪽 → 둘 다 좁으면(휴대폰) 구 아래
const TIP_W = 256;
const TIP_H = 170;
function tipPosition(h, el) {
  const W = el?.clientWidth ?? 0;
  const H = el?.clientHeight ?? 0;
  const midY = (h.top + h.bottom) / 2;
  const top = Math.min(Math.max(midY - TIP_H / 2, 0), Math.max(H - TIP_H, 0));
  if (h.right + 12 + TIP_W <= W) return { left: h.right + 12, top };
  if (h.left - 12 - TIP_W >= 0) return { left: h.left - 12 - TIP_W, top };
  return { left: Math.min(Math.max((h.left + h.right) / 2 - TIP_W / 2, 0), W - TIP_W), top: Math.min(h.bottom + 8, H - TIP_H) };
}
