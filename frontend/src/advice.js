// 예보(24시간) → 사람이 읽는 행동 안내. 화면 로직과 분리해 두면 문구만 바꾸기 쉽다.

const RANK = { 좋음: 0, 보통: 1, 나쁨: 2, 매우나쁨: 3 };

// 시각 → "오늘 오후 9시" / "내일 오전 7시"
export function whenLabel(time, now = new Date()) {
  const t = new Date(time);
  const tomorrow = new Date(now.getTime() + 86400000);
  const day = t.toDateString() === now.toDateString() ? "오늘"
    : t.toDateString() === tomorrow.toDateString() ? "내일" : `${t.getMonth() + 1}/${t.getDate()}`;
  const h = t.getHours();
  const part = h < 12 ? "오전" : "오후";
  return `${day} ${part} ${h % 12 === 0 ? 12 : h % 12}시`;
}

// 등급이 '나쁨' 이상인 연속 구간들: [{ from, to, grade(그 구간의 가장 나쁜 등급), peak }]
export function badSpans(forecast) {
  const spans = [];
  for (const f of forecast) {
    const bad = RANK[f.grade] >= 2;
    const cur = spans[spans.length - 1];
    if (bad && cur && cur.open) {
      cur.to = f.time;
      if (RANK[f.grade] > RANK[cur.grade]) cur.grade = f.grade;
      cur.peak = Math.max(cur.peak, f.pm25);
    } else if (bad) {
      spans.push({ from: f.time, to: f.time, grade: f.grade, peak: f.pm25, open: true });
    } else if (cur) {
      cur.open = false;
    }
  }
  return spans;
}

// 행동 안내 한 묶음: { tone: 등급, title, lines[] }
export function makeAdvice(forecast, now = new Date()) {
  if (!forecast.length) return null;
  const peak = forecast.reduce((a, b) => (b.pm25 > a.pm25 ? b : a));
  const spans = badSpans(forecast);
  if (!spans.length) {
    return {
      tone: peak.grade,
      title: "앞으로 24시간 '보통' 이하 예상",
      lines: [
        `가장 높을 때도 ${Math.round(peak.pm25)}㎍/㎥ (${whenLabel(peak.time, now)}) 정도예요.`,
        "야외 활동 · 환기 모두 괜찮아요.",
      ],
    };
  }
  const worst = spans.some((s) => s.grade === "매우나쁨") ? "매우나쁨" : "나쁨";
  // "오늘 오전 3시 ~ 오늘 오전 10시" → "오늘 오전 3시 ~ 10시" (같은 날 · 같은 오전/오후면 뒤쪽은 줄임)
  const when = spans.map((s) => {
    const a = whenLabel(s.from, now);
    if (s.from === s.to) return a;
    const b = whenLabel(s.to, now).split(" ");
    const [ad, ap] = a.split(" ");
    return `${a} ~ ${b[0] === ad ? (b[1] === ap ? b[2] : `${b[1]} ${b[2]}`) : b.join(" ")}`;
  });
  return {
    tone: worst,
    title: `${when.join(", ")} '${worst}' 예상`,
    lines: worst === "매우나쁨"
      ? ["이 시간대에는 실외 활동을 줄이고, 외출할 때는 보건용 마스크(KF80 이상)를 쓰세요.",
         "창문은 닫아 두고, 환기는 농도가 내려간 뒤 짧게 하세요."]
      : ["장시간 · 격한 실외 활동은 줄이는 게 좋아요. 어린이 · 어르신 · 호흡기가 약한 분은 마스크를 챙기세요.",
         "환기는 이 시간대를 피해서 하세요."],
  };
}
