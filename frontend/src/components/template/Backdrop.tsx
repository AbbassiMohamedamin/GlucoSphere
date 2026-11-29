/**
 * The decorative band behind the dashboard header, ported from the template.
 *
 * Drifting red blood cells and outlined glucose hexagons over a pale blue
 * field, fading into the page background. Purely ornamental, so it is
 * `aria-hidden` and sits behind `<main>` (which is `position: relative`).
 */
export function DashboardBackdrop() {
  return (
    <div
      aria-hidden="true"
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        height: 320,
        overflow: "hidden",
        pointerEvents: "none",
      }}
    >
      <svg
        viewBox="0 0 1440 320"
        preserveAspectRatio="xMidYMin slice"
        style={{ display: "block", width: "100%", height: "100%" }}
      >
        <defs>
          <linearGradient id="bf" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#F5F7FA" stopOpacity="0" />
            <stop offset="1" stopColor="#F5F7FA" />
          </linearGradient>
        </defs>

        <rect width="1440" height="320" fill="#E9EFF9" />
        <path
          d="M-40 230C240 130 440 300 740 200S1220 90 1480 180"
          fill="none"
          stroke="#DDE7F6"
          strokeWidth="84"
          strokeLinecap="round"
        />
        <path
          d="M-40 80C300 10 540 150 820 64S1250 0 1480 50"
          fill="none"
          stroke="#E2EAF7"
          strokeWidth="44"
          strokeLinecap="round"
        />

        {/* Red cells */}
        {[
          { x: 880, y: 196, rx: 24, ry: 15, irx: 11, iry: 6, delay: "0s" },
          { x: 1060, y: 150, rx: 19, ry: 12, irx: 9, iry: 5, delay: "-3s" },
          { x: 1250, y: 130, rx: 26, ry: 16, irx: 12, iry: 6.5, delay: "-6s" },
          { x: 1370, y: 216, rx: 18, ry: 11, irx: 8, iry: 4.5, delay: "-4s" },
        ].map((cell) => (
          <g key={`${cell.x}-${cell.y}`} transform={`translate(${cell.x} ${cell.y})`}>
            <g className="bgf" style={{ animationDelay: cell.delay }}>
              <ellipse rx={cell.rx} ry={cell.ry} fill="#F1BCC3" />
              <ellipse rx={cell.irx} ry={cell.iry} fill="#E59AA5" />
            </g>
          </g>
        ))}

        {/* Glucose hexagons */}
        {[
          { x: 1180, y: 58, points: "0,-13 11,-6.5 11,6.5 0,13 -11,6.5 -11,-6.5", delay: "-2s" },
          { x: 960, y: 70, points: "0,-10 9,-5 9,5 0,10 -9,5 -9,-5", delay: "-7s" },
        ].map((hex) => (
          <g key={`${hex.x}-${hex.y}`} transform={`translate(${hex.x} ${hex.y})`}>
            <g
              className="bgf"
              style={{ animationDelay: hex.delay, animationDuration: "13s" }}
            >
              <polygon
                points={hex.points}
                fill="none"
                stroke="#B4C9EE"
                strokeWidth="3"
              />
            </g>
          </g>
        ))}

        <rect y="170" width="1440" height="150" fill="url(#bf)" />
      </svg>
    </div>
  );
}

/** The beating heart on the "Latest glucose" tile. */
export function HeartMark() {
  return (
    <svg
      width="44"
      height="56"
      viewBox="-22 -32 44 56"
      aria-hidden="true"
      style={{ overflow: "visible" }}
    >
      <g className="beat">
        <path
          d="M0 -30C0 -30 -18 -6 -18 6a18 18 0 0 0 36 0C18 -6 0 -30 0 -30z"
          fill="#C2283A"
        />
        <path d="M0 -30C0 -30 18 -6 18 6a18 18 0 0 1 -18 18z" fill="#9C1C2C" />
        <path
          d="M-10 8a10 10 0 0 0 6 9"
          fill="none"
          stroke="#FFFFFF"
          strokeWidth="3"
          strokeLinecap="round"
          opacity="0.6"
        />
      </g>
    </svg>
  );
}

/** The pulsing dot on the "new profile question" button. */
export function PulseDot({ color = "#C2283A" }: { color?: string }) {
  return (
    <svg
      width="12"
      height="12"
      viewBox="-12 -12 24 24"
      aria-hidden="true"
      style={{ overflow: "visible" }}
    >
      <circle className="ring" r="5" fill="none" stroke={color} strokeWidth="2" />
      <circle r="5" fill={color} />
    </svg>
  );
}

/** The "sugar devil" mascot swimming through the daily-tip vessel. */
export function DailyTipVessel() {
  return (
    <svg viewBox="0 0 320 60" aria-hidden="true" style={{ width: "100%", height: "auto" }}>
      <defs>
        <clipPath id="dv">
          <rect x="0" y="6" width="320" height="48" rx="24" />
        </clipPath>
      </defs>
      <rect
        x="0" y="6" width="320" height="48" rx="24"
        fill="#152E4A" stroke="#2A4563" strokeWidth="1.5"
      />
      <g clipPath="url(#dv)">
        {[
          { y: 22, rx: 15, ry: 9, irx: 7, iry: 3.5, fill: "#D2434F", delay: "0s", dur: "6s" },
          { y: 40, rx: 15, ry: 9, irx: 7, iry: 3.5, fill: "#D2434F", delay: "-2s", dur: "7.5s" },
          { y: 26, rx: 13, ry: 8, irx: 6, iry: 3, fill: "#E2586A", delay: "-4s", dur: "6s" },
        ].map((cell, index) => (
          <g key={index} transform={`translate(0 ${cell.y})`}>
            <g
              className="flow"
              style={{ animationDelay: cell.delay, animationDuration: cell.dur }}
            >
              <ellipse rx={cell.rx} ry={cell.ry} fill={cell.fill} />
              <ellipse rx={cell.irx} ry={cell.iry} fill="#A82033" />
            </g>
          </g>
        ))}
        {[
          { y: 34, delay: "-1s", dur: "4.5s" },
          { y: 30, delay: "-3.2s", dur: "5s" },
        ].map((hex, index) => (
          <g key={`h${index}`} transform={`translate(0 ${hex.y})`}>
            <g
              className="flow"
              style={{ animationDelay: hex.delay, animationDuration: hex.dur }}
            >
              <polygon
                points="0,-7 6,-3.5 6,3.5 0,7 -6,3.5 -6,-3.5"
                fill="#0B1F33"
                stroke="#8DB8FF"
                strokeWidth="2"
              />
            </g>
          </g>
        ))}
        <g transform="translate(0 30)">
          <g className="flow" style={{ animationDelay: "-5s", animationDuration: "6.5s" }}>
            <g transform="scale(0.42)">
              <path
                d="M-18 14c-12 4 -16 -6 -10 -12"
                fill="none" stroke="#E2586A" strokeWidth="3" strokeLinecap="round"
              />
              <path d="M-28 2l6 -4 -9 -3z" fill="#E2586A" />
              <path d="M-15 -19c-5 -7 -4 -14 1 -17c0 6 3 10 8 13z" fill="#E2586A" />
              <path d="M15 -19c5 -7 4 -14 -1 -17c0 6 -3 10 -8 13z" fill="#E2586A" />
              <rect x="-20" y="-20" width="40" height="40" rx="7" fill="#FFFFFF" />
              <path
                d="M-14 -9l9 4M14 -9l-9 4"
                stroke="#0B1F33" strokeWidth="3" strokeLinecap="round"
              />
              <circle cx="-8" cy="-1" r="3" fill="#C2283A" />
              <circle cx="8" cy="-1" r="3" fill="#C2283A" />
              <path d="M-9 7c4 7 14 7 18 0z" fill="#0B1F33" />
              <path
                d="M20 6H42M42 -1v14M42 -1h7M42 6h8M42 13h7"
                fill="none" stroke="#E2586A" strokeWidth="3"
                strokeLinecap="round" strokeLinejoin="round"
              />
            </g>
          </g>
        </g>
      </g>
    </svg>
  );
}
