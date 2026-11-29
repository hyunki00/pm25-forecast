// 등급 → 색 클래스 (backend의 forecaster/config.py GRADES와 같은 이름)
export const GRADE_STYLE = {
  좋음: "bg-good text-white",
  보통: "bg-normal text-white",
  나쁨: "bg-bad text-white",
  매우나쁨: "bg-verybad text-white",
};

export const GRADE_COLOR = {
  좋음: "#3B82F6",
  보통: "#22A06B",
  나쁨: "#F59E0B",
  매우나쁨: "#DC2626",
};

export function GradeBadge({ grade }) {
  if (!grade) return <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs text-muted">자료 없음</span>;
  return <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${GRADE_STYLE[grade]}`}>{grade}</span>;
}
