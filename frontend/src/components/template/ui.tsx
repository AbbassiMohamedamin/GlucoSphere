/**
 * The template's repeated inline styles, named once.
 *
 * The template re-declared the same card, pill, tile and button as inline
 * `style` attributes on all 13 pages. These are those exact values; nothing
 * here is a reinterpretation. Where the template varied a value per page
 * (card padding is 22px on tiles, 24px on sections) the variation is a
 * parameter rather than an average.
 */

import type { CSSProperties, ReactNode } from "react";
import { BrandMark } from "./TopBar";
import { Icon } from "./Icons";

export const INK = "#0B1F33";
export const INK_MUTED = "#4B5B6E";
export const INK_SUBTLE = "#8493A6";
export const LINE = "#DCE3EC";
export const LINE_SOFT = "#E6EBF2";
export const PRIMARY = "#1657C4";
export const CARD_SHADOW = "0 1px 2px rgba(11,31,51,0.05)";

export const SANS = "'Plus Jakarta Sans', sans-serif";
export const SERIF = "'Instrument Serif', serif";

export function card(padding = 24): CSSProperties {
  return {
    padding,
    borderRadius: 14,
    background: "#FFFFFF",
    border: `1px solid ${LINE}`,
    boxShadow: CARD_SHADOW,
  };
}

/** The template's h1: Instrument Serif 46px. */
export const h1Style: CSSProperties = {
  margin: 0,
  fontFamily: SERIF,
  fontWeight: 400,
  fontSize: 46,
  lineHeight: 1.05,
  letterSpacing: "-0.01em",
};

/** The template's section heading: Plus Jakarta Sans 19px. */
export const h2Style: CSSProperties = {
  margin: 0,
  fontFamily: SANS,
  fontSize: 19,
  letterSpacing: "-0.01em",
};

export const subStyle: CSSProperties = {
  margin: 0,
  fontSize: 15,
  color: INK_MUTED,
};

/** The 36px extrabold number on every KPI tile. */
export const kpiNumber: CSSProperties = {
  fontFamily: SANS,
  fontSize: 36,
  fontWeight: 800,
  lineHeight: 1,
  letterSpacing: "-0.02em",
};

/** The small grey unit that trails a KPI number. */
export const kpiUnit: CSSProperties = {
  fontFamily: SANS,
  fontSize: 15,
  fontWeight: 500,
  letterSpacing: 0,
  color: INK_MUTED,
};

export const kpiLabel: CSSProperties = {
  fontSize: 14,
  fontWeight: 500,
  color: INK_MUTED,
};

export function pill(background: string, color: string): CSSProperties {
  return {
    alignSelf: "flex-start",
    padding: "3px 10px",
    borderRadius: 999,
    background,
    fontSize: 13,
    fontWeight: 600,
    color,
  };
}

export const PILL_GOOD = pill("#E3F4F1", "#0F766E");
export const PILL_WARN = pill("#FDF0DF", "#8A3F06");
export const PILL_BAD = pill("#FCEBED", "#8E1626");
export const PILL_NEUTRAL = pill("#EEF2F7", INK_MUTED);

export function primaryButton(): CSSProperties {
  return {
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    minHeight: 46,
    padding: "0 18px",
    borderRadius: 10,
    background: PRIMARY,
    border: "1px solid " + PRIMARY,
    color: "#FFFFFF",
    fontFamily: SANS,
    fontWeight: 600,
    fontSize: 15,
    textDecoration: "none",
    cursor: "pointer",
  };
}

export function secondaryButton(): CSSProperties {
  return {
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    minHeight: 46,
    padding: "0 18px",
    borderRadius: 10,
    background: "#FFFFFF",
    border: `1px solid ${LINE}`,
    color: INK,
    fontFamily: SANS,
    fontWeight: 600,
    fontSize: 15,
    textDecoration: "none",
    cursor: "pointer",
  };
}

/** The red "1 new profile question" button from the dashboard header. */
export const alertButton: CSSProperties = {
  display: "inline-flex",
  alignItems: "center",
  gap: 10,
  minHeight: 46,
  padding: "0 16px",
  borderRadius: 10,
  background: "#FCEBED",
  border: "1px solid #E9A6AF",
  color: "#8E1626",
  fontWeight: 600,
  fontSize: 15,
  textDecoration: "none",
  cursor: "pointer",
};

/** Form field styling, from the sign-in and medical-report pages. */
export const fieldStyle: CSSProperties = {
  width: "100%",
  boxSizing: "border-box",
  minHeight: 46,
  padding: "0 12px",
  borderRadius: 10,
  border: `1px solid ${LINE}`,
  background: "#FFFFFF",
  color: INK,
  fontFamily: SANS,
  fontSize: 15,
};

export const labelStyle: CSSProperties = {
  display: "block",
  marginBottom: 6,
  fontSize: 14,
  fontWeight: 600,
  color: INK_MUTED,
};

/** The 8px progress track used on the KPI tiles. */
export function ProgressTrack({
  value,
  color = PRIMARY,
  delay,
}: {
  value: number;
  color?: string;
  delay?: string;
}) {
  const percent = Math.max(0, Math.min(1, value)) * 100;
  return (
    <div
      aria-hidden="true"
      style={{
        height: 8,
        marginTop: 6,
        borderRadius: 999,
        background: LINE_SOFT,
        overflow: "hidden",
      }}
    >
      <div
        style={{
          width: `${percent}%`,
          height: "100%",
          borderRadius: 999,
          background: color,
          animation: `grow 1.2s ${delay ?? "0s"} ease-out both`,
        }}
      />
    </div>
  );
}

/** A dashboard KPI tile: white card, label, big number, optional extras. */
export function Tile({
  label,
  children,
  delay = 0,
  aside,
}: {
  label: string;
  children: ReactNode;
  delay?: number;
  aside?: ReactNode;
}) {
  return (
    <div
      className="lift"
      style={{
        ...card(22),
        display: "flex",
        justifyContent: "space-between",
        gap: 12,
        animation: `rise .5s ${delay}s both`,
      }}
    >
      <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
        <span style={kpiLabel}>{label}</span>
        {children}
      </div>
      {aside}
    </div>
  );
}

export function Section({
  title,
  action,
  children,
  style,
  gap = 16,
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  style?: CSSProperties;
  gap?: number;
}) {
  return (
    <section
      style={{
        ...card(24),
        display: "flex",
        flexDirection: "column",
        gap,
        minWidth: 0,
        ...style,
      }}
    >
      {(title || action) && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
          }}
        >
          {title && <h2 style={h2Style}>{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

/** The template's `.row` list item with a blue arrow. */
export function ArrowRow({
  children,
  onClick,
  href,
  first,
  danger,
}: {
  children: ReactNode;
  onClick?: () => void;
  href?: string;
  first?: boolean;
  danger?: boolean;
}) {
  const style: CSSProperties = {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 12,
    width: "100%",
    minHeight: 52,
    padding: "0 12px",
    borderRadius: 10,
    borderTop: first ? undefined : `1px solid #EEF2F7`,
    background: "none",
    border: first ? "none" : undefined,
    color: danger ? "#8E1626" : INK,
    fontFamily: SANS,
    fontSize: 15,
    fontWeight: danger ? 600 : 500,
    textDecoration: "none",
    textAlign: "left",
    cursor: "pointer",
  };
  const inner = (
    <>
      {children}
      <span aria-hidden="true" style={{ color: danger ? "#8E1626" : PRIMARY }}>
        →
      </span>
    </>
  );
  return href ? (
    <a className="row" href={href} style={style}>
      {inner}
    </a>
  ) : (
    <button className="row" type="button" onClick={onClick} style={style}>
      {inner}
    </button>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="gs-loading" role="status">
      <span className="gs-loading-icon"><Icon name="activity" size={24} /></span>
      <span>{label}…</span>
    </div>
  );
}

export function LoadingScreen({ label }: { label: string }) {
  return (
    <div className="gs-splash" role="status">
      <div className="gs-splash-content">
        <span className="gs-splash-mark"><BrandMark /></span>
        <strong className="gs-splash-name">GlucoSphere</strong>
        <span className="gs-splash-track" aria-hidden="true" />
        <span className="gs-splash-label">{label}…</span>
      </div>
    </div>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : "Something went wrong.";
  return (
    <p
      role="alert"
      style={{
        margin: 0,
        padding: "10px 14px",
        borderRadius: 10,
        background: "#FCEBED",
        border: "1px solid #E9A6AF",
        color: "#8E1626",
        fontSize: 14,
      }}
    >
      {message}
    </p>
  );
}
