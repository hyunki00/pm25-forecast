import { NavLink, Outlet } from "react-router-dom";

const MENU = [
  { to: "/", label: "서울 지도" },
  { to: "/accuracy", label: "어제 예보 채점" },
  { to: "/dashboard", label: "모델 성능" },
  { to: "/about", label: "알아두기" },
];

export default function Layout() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-surface">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-4">
          <NavLink to="/" className="text-lg font-black">내일 숨 쉬기 좋은 날</NavLink>
          <div className="flex gap-4 text-sm">
            {MENU.map((m) => (
              <NavLink key={m.to} to={m.to} end
                className={({ isActive }) => (isActive ? "font-bold text-accent" : "text-muted hover:text-ink")}>
                {m.label}
              </NavLink>
            ))}
          </div>
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8">
        <Outlet />
      </main>
      <footer className="mx-auto max-w-5xl px-4 pb-8 text-xs text-muted">
        학습용 프로젝트이며 공식 예보가 아닙니다 · 데이터: 한국환경공단 에어코리아, 기상청
      </footer>
    </div>
  );
}
