// 에어캐스트 서울 로고: 바람 두 줄기가 먼지 알갱이(등급 색)를 흩어 보내는 모양 (배경 없이 선만)
// public/favicon.svg와 같은 그림 (브라우저 탭 아이콘)
export function LogoMark({ size = 32, className = "" }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" className={className} aria-hidden="true">
      <path d="M8 25h27a8 8 0 1 0-8-8" fill="none" stroke="#2563EB" strokeWidth="5.5" strokeLinecap="round" pathLength="100" />
      <path d="M8 37h35a8 8 0 1 1-8 8" fill="none" stroke="#60A5FA" strokeWidth="5.5" strokeLinecap="round" pathLength="100" />
      <circle cx="50" cy="15" r="4" fill="#22A06B" />
      <circle cx="57" cy="25" r="3.2" fill="#F59E0B" />
      <circle cx="17" cy="52" r="3" fill="#DC2626" />
    </svg>
  );
}

export default function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark size={34} />
      <span className="leading-none">
        <span className="block text-lg font-black tracking-tight">에어캐스트 서울</span>
        <span className="mt-1 block text-[9.5px] font-bold tracking-[0.25em] text-muted">AIRCAST SEOUL</span>
      </span>
    </span>
  );
}
