import { Link, NavLink } from "react-router-dom";
import type { CSSProperties } from "react";
import { useId, useState } from "react";

import { useAuth } from "@/app/auth";

const NAV = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/explain", label: "Why my score" },
  { to: "/news", label: "News" },
  { to: "/forums", label: "Forums" },
  { to: "/profile-bot", label: "Profile bot" },
  { to: "/report", label: "My report" },
  { to: "/assistant", label: "Assistant" },
  { to: "/learn", label: "Learn" },
  { to: "/game", label: "Game" },
];

const headerStyle: CSSProperties = {
  display: "flex",
  flexWrap: "wrap",
  alignItems: "center",
  gap: "8px 24px",
  padding: "10px 32px",
  background: "#FFFFFF",
  borderBottom: "1px solid #DCE3EC",
};

const brandStyle: CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: 8,
  minHeight: 44,
  color: "#0B1F33",
  textDecoration: "none",
  fontFamily: "'Plus Jakarta Sans', sans-serif",
  fontWeight: 800,
  fontSize: 19,
  letterSpacing: "-0.02em",
};

const avatarStyle: CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  justifyContent: "center",
  width: 40,
  height: 40,
  borderRadius: "50%",
  background: "#E8F0FC",
  color: "#1657C4",
  fontWeight: 600,
  fontSize: 14,
  textDecoration: "none",
};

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
  const [menuOpen, setMenuOpen] = useState(false);
  const navId = useId();
  const name = user ? `${user.first_name} ${user.last_name[0] ?? ""}.` : "Account";

  return (
    <header className="gs-topbar" style={headerStyle}>
      <Link to="/" style={brandStyle}>
        <BrandMark />
        GlucoSphere
      </Link>

      <button type="button" className="gs-menu-toggle" aria-controls={navId}
        aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)}>
        {menuOpen ? "Close menu" : "Menu"}
      </button>
      <nav
        id={navId}
        className="gs-main-nav"
        data-open={menuOpen}
        aria-label="Main"
        style={{ display: "flex", flexWrap: "wrap", gap: 2, flexGrow: 1 }}
      >
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => (isActive ? "nl on" : "nl")}
            onClick={() => setMenuOpen(false)}
          >
            {item.label}
          </NavLink>
        ))}
        {hasRole("admin", "clinician") && (
          <NavLink to="/admin" className={({ isActive }) => (isActive ? "nl on" : "nl")}
            onClick={() => setMenuOpen(false)}>
            Admin
          </NavLink>
        )}
      </nav>

      <Link
        to="/settings"
        className="gs-account"
        aria-label={`Account: ${name}`}
        title={user?.email}
        style={avatarStyle}
      >
        {user?.initials ?? "?"}
      </Link>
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
