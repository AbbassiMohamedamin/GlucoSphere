import { Link, NavLink, useLocation } from "react-router-dom";
import type { CSSProperties } from "react";
import { useEffect, useId, useRef, useState } from "react";

import { useAuth } from "@/app/auth";
import { Icon, type IconName } from "./Icons";

type Destination = { to: string; label: string; icon: IconName };
const PRIMARY: Destination[] = [
  { to: "/dashboard", label: "Dashboard", icon: "activity" },
  { to: "/assistant", label: "Assistant", icon: "spark" },
  { to: "/report", label: "My report", icon: "list" },
];
const HEALTH: Destination[] = [
  { to: "/explain", label: "Why my score", icon: "eye" },
  { to: "/profile-bot", label: "Profile bot", icon: "user" },
];
const EXPLORE: Destination[] = [
  { to: "/news", label: "News", icon: "layers" },
  { to: "/forums", label: "Forums", icon: "chat" },
  { to: "/learn", label: "Learn", icon: "bulb" },
  { to: "/game", label: "Game", icon: "flame" },
];
const ADMIN: Destination = { to: "/admin", label: "Admin", icon: "shield" };

export function BrandMark() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 2.5c3.5 4.2 6.5 7.6 6.5 11.3A6.5 6.5 0 0 1 12 20.5a6.5 6.5 0 0 1-6.5-6.7C5.5 10.1 8.5 6.7 12 2.5z"
        fill="#C2283A"
      />
      <path
        d="M9 14.5a3.2 3.2 0 0 0 2.5 3"
        stroke="#FFFFFF"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function TopBar() {
  const { user, hasRole } = useAuth();
  const { pathname } = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const navId = useId();
  const more = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const name = user ? `${user.first_name} ${user.last_name[0] ?? ""}.` : "Account";
  const groups = [
    { title: "My health", links: HEALTH },
    { title: "Explore", links: EXPLORE },
    ...(hasRole("admin", "clinician") ? [{ title: "Workspace", links: [ADMIN] }] : []),
  ];
  const moreActive = groups.some(({ links }) => links.some(({ to }) => pathname === to || pathname.startsWith(to + "/")));

  useEffect(() => {
    if (!menuOpen) return;
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !more.current?.contains(event.target)) setMenuOpen(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      setMenuOpen(false);
      toggle.current?.focus();
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [menuOpen]);

  return (
    <header className="gs-topbar">
      <div className="gs-topbar-inner">
        <Link to="/dashboard" className="gs-nav-brand">
          <span className="gs-brand-tile"><BrandMark /></span>
          GlucoSphere
        </Link>
        <nav className="gs-main-nav" aria-label="Main">
          {PRIMARY.map(({ to, label, icon }) => (
            <NavLink key={to} to={to} className="gs-nav-tab" onClick={() => setMenuOpen(false)}>
              <Icon name={icon} />
              {label}
            </NavLink>
          ))}
          <div className="gs-nav-more" ref={more}
            onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setMenuOpen(false); }}>
            <button ref={toggle} type="button" className="gs-nav-tab" data-current={moreActive}
              aria-controls={navId} aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)}>
              <Icon name="layers" /> More
            </button>
            <div id={navId} className="gs-nav-panel" hidden={!menuOpen}>
              {groups.map(({ title, links }) => (
                <section key={title} aria-label={title}>
                  <h2>{title}</h2>
                  {links.map(({ to, label, icon }) => (
                    <NavLink key={to} to={to} onClick={() => { setMenuOpen(false); toggle.current?.focus(); }}>
                      <Icon name={icon} size={17} />
                      {label}
                    </NavLink>
                  ))}
                </section>
              ))}
            </div>
          </div>
        </nav>
        <NavLink to="/settings" className="gs-account" aria-label={`Account: ${name}`} title={user?.email}>
          <span>{user?.initials ?? "?"}</span>
          <span className="gs-account-name">{name}</span>
        </NavLink>
      </div>
    </header>
  );
}

/** The page frame every app screen sits in. */
export function AppFrame({ children }: { children: React.ReactNode }) {
  return (
    <div
      style={{
        fontFamily: "'Plus Jakarta Sans', system-ui, sans-serif",
        color: "#0B1F33",
        background: "#F5F7FA",
        minHeight: "100vh",
      }}
    >
      <TopBar />
      {children}
    </div>
  );
}

/** `<main>` with the template's 1240px column and 32px padding. */
export function Main({
  children,
  gap = 24,
  style,
}: {
  children: React.ReactNode;
  gap?: number;
  style?: CSSProperties;
}) {
  return (
    <main
      style={{
        position: "relative",
        maxWidth: 1240,
        margin: "0 auto",
        padding: 32,
        display: "flex",
        flexDirection: "column",
        gap,
        ...style,
      }}
    >
      {children}
    </main>
  );
}
