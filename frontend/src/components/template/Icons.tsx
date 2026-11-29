/** Small line icons in the template's style (2px strokes, round joins). */
import type { CSSProperties, ReactNode } from "react";

export type IconName =
  | "info" | "alert" | "siren" | "check" | "bulb" | "eye" | "flame" | "chat"
  | "leaf" | "activity" | "heart" | "pill" | "arrow" | "spark" | "list" | "layers" | "user" | "shield";

const PATHS: Record<IconName, ReactNode> = {
  info: (<><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 7.5v.01" /></>),
  alert: (<><path d="M12 3l9.5 17h-19z" /><path d="M12 10v4.5M12 17.5v.01" /></>),
  siren: (<><path d="M6 18v-6a6 6 0 0 1 12 0v6" /><path d="M4 18h16v3H4zM12 3v2M4.2 6.2l1.4 1.4M19.8 6.2l-1.4 1.4" /></>),
  check: (<><circle cx="12" cy="12" r="9" /><path d="M8 12.5l3 3 5-6" /></>),
  bulb: (<><path d="M9 18h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z" /></>),
  eye: (<><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>),
  flame: (<path d="M12 3c1 3.5 5 5.5 5 10a5 5 0 0 1-10 0c0-2.2 1.2-3.6 2.4-4.8C10.6 10 11 11.6 11 13c1-1.5 1.5-4.5 1-10z" />),
  chat: (<><path d="M4 5h16v11H9l-5 4z" /><path d="M8 9.5h8M8 12.5h5" /></>),
  leaf: (<><path d="M5 19c0-8 5-13 15-14-1 10-6 15-14 15" /><path d="M5 19c3-4 6-6 9-7" /></>),
  activity: (<path d="M3 12h4l3-7 4 14 3-7h4" />),
  heart: (<path d="M12 20s-7-4.4-9-9a5 5 0 0 1 9-3 5 5 0 0 1 9 3c-2 4.6-9 9-9 9z" />),
  pill: (<><rect x="3" y="9" width="18" height="7" rx="3.5" transform="rotate(-35 12 12.5)" /><path d="M9.5 8.5l5 7" /></>),
  arrow: (<path d="M5 12h14M13 6l6 6-6 6" />),
  spark: (<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />),
  list: (<path d="M9 6h11M9 12h11M9 18h11M4.5 6v.01M4.5 12v.01M4.5 18v.01" />),
  layers: (<><path d="M12 3l9 5-9 5-9-5z" /><path d="M3 13l9 5 9-5" /></>),
  user: (<><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>),
  shield: (<><path d="M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6z" /><path d="M8.5 12l2.5 2.5 4.5-5" /></>),
};

export function Icon({ name, size = 18, color = "currentColor", style }: { name: IconName; size?: number; color?: string; style?: CSSProperties }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flexShrink: 0, ...style }}>
      {PATHS[name]}
    </svg>
  );
}

/** A tinted square badge holding an icon, as on the template's result cards. */
export function IconBadge({ name, tint, ink, size = 32 }: { name: IconName; tint: string; ink: string; size?: number }) {
  return (
    <span aria-hidden="true" style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: size, height: size, borderRadius: 9, background: tint, flexShrink: 0 }}>
      <Icon name={name} size={Math.round(size * 0.56)} color={ink} />
    </span>
  );
}
