import { useEffect, useState } from "react";
import { LogoMark } from "./Logo.jsx";

// 로딩 막대: 얼마나 걸릴지 모르므로 왼쪽 → 오른쪽으로 계속 흐르는 막대 (index.css의 loading-bar)
function Bar() {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-line">
      <div className="loading-bar h-full w-1/3 rounded-full bg-accent" />
    </div>
  );
}

/**
 * 로딩 화면. 무료 서버(Render)는 쉬다가 깨어나는 데 최대 1분 걸려서, 3초가 넘으면 그 이유를 알려 준다.
 * compact: 화면 일부만 다시 불러올 때 (예: 성적표에서 날짜 바꾸기) 막대만
 */
export default function Loading({ compact = false }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const id = setTimeout(() => setSlow(true), 3000);
    return () => clearTimeout(id);
  }, []);

  if (compact) {
    return <div className="mt-6" role="status" aria-label="불러오는 중"><Bar /></div>;
  }
  return (
    <div role="status" aria-live="polite" className="mx-auto flex max-w-sm flex-col items-center py-20 text-center">
      <LogoMark size={64} className="loading-wind" />
      <div className="mt-6 w-full"><Bar /></div>
      <p className="mt-4 font-bold">불러오는 중…</p>
      {slow && (
        <p className="mt-1 text-sm text-muted">잠들어 있던 무료 서버를 깨우고 있어요. 처음 접속하면 최대 1분쯤 걸려요.</p>
      )}
    </div>
  );
}
