import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { Logo } from "../ui/Logo";

const NAV = [
  { to: "/", label: "Dashboard" },
  { to: "/live", label: "Live" },
  { to: "/evidence", label: "Evidence" },
  { to: "/geography", label: "Geography" },
  { to: "/analytics", label: "Analytics" },
];

export function Header() {
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!menuOpen) return;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = "";
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  return (
    <header className="site-header sticky top-0 z-40">
      <div className="max-w-[1400px] mx-auto flex items-center justify-between gap-4 px-5 sm:px-6 md:px-[40px] py-4 md:py-[28px]">
        <div className="logo-wrap flex items-center gap-3 shrink-0 animate-header-rise">
          <Logo size={26} className="logo-ring" />
          <span className="text-[15px] font-black tracking-[0.2em] uppercase font-mono">Chakravyuh</span>
        </div>

        <nav className="hidden md:flex items-center gap-8" aria-label="Primary">
          {NAV.map(({ to, label }, i) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) => `top-nav-link animate-header-rise ${isActive ? "active" : ""}`}
              style={{ animationDelay: `${0.1 + i * 0.05}s` }}
            >
              {label}
            </NavLink>
          ))}
        </nav>

        <div
          className="hidden sm:flex items-center gap-2 live-indicator shrink-0 animate-header-rise"
          style={{ animationDelay: `${0.1 + NAV.length * 0.05 + 0.05}s` }}
        >
          <span className="w-2 h-2 rounded-full bg-yes animate-pulse-dot" aria-hidden="true" />
          <span className="hidden md:inline">Live · 12,480 tx/min</span>
          <span className="md:hidden">Live</span>
        </div>

        <button
          type="button"
          onClick={() => setMenuOpen(true)}
          aria-label="Open navigation"
          className="md:hidden p-1.5 -mr-1.5 rounded-[8px] text-text-secondary hover:bg-secondary hover:text-text"
        >
          <MenuIcon />
        </button>
      </div>

      {menuOpen && (
        <div className="nav-mobile-panel md:hidden">
          <div className="backdrop" onClick={() => setMenuOpen(false)} aria-hidden="true" />
          <div className="panel">
            <div className="flex items-center justify-between mb-8">
              <div className="logo-wrap flex items-center gap-3">
                <Logo size={24} className="logo-ring" />
                <span className="text-[14px] font-black tracking-[0.2em] uppercase font-mono">Chakravyuh</span>
              </div>
              <button
                type="button"
                onClick={() => setMenuOpen(false)}
                aria-label="Close navigation"
                className="p-1.5 -mr-1.5 rounded-[8px] text-text-secondary hover:bg-secondary hover:text-text"
              >
                <CloseIcon />
              </button>
            </div>
            <nav className="flex flex-col" aria-label="Primary">
              {NAV.map(({ to, label }, i) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  onClick={() => setMenuOpen(false)}
                  className={({ isActive }) => `mobile-nav-link animate-header-rise ${isActive ? "active" : ""}`}
                  style={{ animationDelay: `${i * 0.05}s` }}
                >
                  {label}
                </NavLink>
              ))}
            </nav>
            <div className="mt-auto pt-6 text-[11px] leading-relaxed text-text-muted border-t border-border-faint font-medium">
              Synthetic data. Flags for review — never blocks a payment.
            </div>
          </div>
        </div>
      )}
    </header>
  );
}

function MenuIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 16 16" fill="none">
      <path d="M2 4h12M2 8h12M2 12h12" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <path d="M3 3l10 10M13 3L3 13" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}
