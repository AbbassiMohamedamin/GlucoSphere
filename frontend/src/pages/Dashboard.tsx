import { useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";

import { useAddGlucose, useDashboard } from "@/api/hooks";
import type { Dashboard as DashboardData, TimelinePoint } from "@/api/types";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { Spinner } from "@/components/template/ui";
import { BAND_TEXT, featureName } from "@/lib/plain";
import { useCountUp } from "@/lib/motion";
import { DashboardCss } from "@/template/css";
import { DashboardView } from "@/template/Dashboard.view";

const LOW = 70;
const HIGH = 180;

export default function Dashboard() {
  const { data, error } = useDashboard();

  if (error) return <Shell><p style={{ padding: 32 }}>Could not load your dashboard.</p></Shell>;
  if (!data) return <Shell><main><Spinner label="Loading your dashboard" /></main></Shell>;
  return <Loaded data={data} />;
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div style={{ fontFamily: "'Plus Jakarta Sans', system-ui, sans-serif", minHeight: "100vh", background: "#F5F7FA" }}>
      <PageStyle css={DashboardCss} />
      <TopBar />
      {children}
    </div>
  );
}

function Loaded({ data }: { data: DashboardData }) {
  const readings = data.glucose_today;
  const latest = readings.at(-1);
  const inRange = latest != null && latest.value >= LOW && latest.value <= HIGH;
  const tir = data.kpis.find((k) => k.key === "time_in_range");
  const streak = data.kpis.find((k) => k.key === "streak");
  const done = data.risk.completeness;
  const glucoseShown = useCountUp(latest?.value ?? null);

  const v = {
    header: <TopBar />,
    greeting: data.greeting,
    hasNew: data.unread_questions > 0,
    newLabel: `${data.unread_questions} new profile question${data.unread_questions === 1 ? "" : "s"}`,
    glucoseValue: glucoseShown == null ? "—" : Math.round(glucoseShown),
    glucosePill: latest
      ? inRange
        ? { bg: "#E3F4F1", fg: "#0F766E", label: "In range" }
        : { bg: "#FCEBED", fg: "#8E1626", label: latest.value > HIGH ? "Above range" : "Below range" }
      : { bg: "#EEF2F7", fg: "#4B5B6E", label: "No reading yet" },
    tir: tir?.progress != null ? tir.value : "—",
    tirWidth: `${Math.round((tir?.progress ?? 0) * 100)}%`,
    streak: streak ? streak.value.replace(" days", "") : "0",
    answered: done.answered_count,
    total: done.total_count,
    completeWidth: `${Math.round(done.weighted * 100)}%`,
    riskCard: <RiskCard data={data} />,
    glucoseChart: <GlucoseChart readings={readings} />,
    addReading: <AddReading />,
    tip: data.tip,
    news: data.news.map((n) => ({
      key: n.id,
      title: n.title,
      meta: `${n.category} · ${new Date(n.published_at).toLocaleDateString()}`,
      href: `/news/${n.slug}`,
    })),
    forum: data.forum.map((t) => ({
      key: t.id,
      title: t.title,
      meta: `${t.category} · ${t.reply_count} ${t.reply_count === 1 ? "reply" : "replies"}`,
      href: `/forums/${t.id}`,
    })),
  };

  return (
    <>
      <PageStyle css={DashboardCss} />
      <DashboardView v={v} />
    </>
  );
}

// --------------------------------------------------------------------------- //

const card: CSSProperties = {
  padding: 24, borderRadius: 14, background: "#FFFFFF", border: "1px solid #DCE3EC",
  boxShadow: "0 1px 2px rgba(11,31,51,0.05)",
};

/** The risk score in plain words. Built from the template's card language. */
function RiskCard({ data }: { data: DashboardData }) {
  const risk = data.risk.lifestyle;
  const [why, setWhy] = useState(false);
  const shown = useCountUp(risk ? risk.probability * 100 : null);
  const done = data.risk.completeness;

  if (!risk) {
    return (
      <section data-tour="risk" style={{ ...card, display: "flex", flexWrap: "wrap", alignItems: "center", gap: 16, animation: "rise .5s .3s both" }}>
        <div style={{ flex: "1 1 300px" }}>
          <h2 style={h2}>Your diabetes risk</h2>
          <p style={{ margin: "6px 0 0", fontSize: 15, color: "#4B5B6E" }}>
            Answer a few short questions and your score appears here.
          </p>
        </div>
        <Link to="/profile-bot" className="btn" style={button}>Start the questions</Link>
      </section>
    );
  }

  const band = BAND_TEXT[risk.band];
  const drivers = (risk.drivers ?? []).filter((d) => d.direction !== "unknown").slice(0, 4);

  return (
    <section data-tour="risk" style={{ ...card, display: "flex", flexDirection: "column", gap: 16, animation: "rise .5s .3s both" }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <h2 style={h2}>Your diabetes risk</h2>
        <Link to="/explain" style={{ fontWeight: 600, fontSize: 14 }}>Why this score?</Link>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 28 }}>
        <Gauge value={risk.probability} threshold={risk.threshold} color={band.fg} shown={shown ?? 0} />
        <div style={{ flex: "1 1 280px", display: "flex", flexDirection: "column", gap: 8 }}>
          <span style={{ alignSelf: "flex-start", padding: "4px 12px", borderRadius: 999, background: band.bg, color: band.fg, fontSize: 14, fontWeight: 700 }}>
            {band.label} risk
          </span>
          <p style={{ margin: 0, fontSize: 16, lineHeight: 1.5 }}>{band.say}</p>
          <p style={{ margin: 0, fontSize: 14, color: "#4B5B6E" }}>
            Based on {done.answered_count} of {done.total_count} answers.{" "}
            {done.answered_count < done.total_count && (
              <Link to="/profile-bot" style={{ fontWeight: 600 }}>Answer more to make it more accurate</Link>
            )}
          </p>
        </div>
        <Trend points={data.timeline} />
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", borderTop: "1px solid #E6EBF2", paddingTop: 14 }}>
        {drivers.length > 0 && (
          <button type="button" className="sm" onClick={() => setWhy(!why)} aria-expanded={why} style={smallButton}>
            {why ? "Hide what affects it" : "What affects my score?"}
          </button>
        )}
        <Link to="/explain" className="sm" style={{ ...smallButton, display: "inline-flex", alignItems: "center", textDecoration: "none" }}>
          Full explanation and what-if
        </Link>
        <span style={{ fontSize: 14, color: "#4B5B6E", marginLeft: "auto" }}>
          Clinical score:{" "}
          {data.risk.clinical ? (
            <strong style={{ color: "#0B1F33" }}>{Math.round(data.risk.clinical.probability * 100)}%</strong>
          ) : (
            <Link to="/report" style={{ fontWeight: 600 }}>add an HbA1c result to unlock it</Link>
          )}
        </span>
      </div>

      {why && (
        <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 10, animation: "rise .3s both" }}>
          {drivers.map((d) => {
            const up = d.direction === "increases";
            return (
              <li key={d.feature} style={{ display: "flex", alignItems: "center", gap: 10, padding: "10px 12px", borderRadius: 10, background: up ? "#FCEBED" : "#E3F4F1" }}>
                <span aria-hidden="true" style={{ fontSize: 18, fontWeight: 800, color: up ? "#C2283A" : "#0F766E" }}>{up ? "↑" : "↓"}</span>
                <span style={{ fontSize: 15 }}>
                  <strong>{featureName(d.feature)}</strong> {up ? "raises" : "lowers"} your score
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function Gauge({ value, threshold, color, shown }: { value: number; threshold: number; color: string; shown: number }) {
  const r = 52;
  const half = Math.PI * r;
  return (
    <svg width="150" height="92" viewBox="0 0 150 92" role="img" aria-label={`Risk score ${Math.round(value * 100)} percent`}>
      <path d="M 15 80 A 60 60 0 0 1 135 80" transform="translate(0 0) scale(1)" fill="none" stroke="#E6EBF2" strokeWidth="14" strokeLinecap="round" />
      <path
        d="M 15 80 A 60 60 0 0 1 135 80"
        fill="none" stroke={color} strokeWidth="14" strokeLinecap="round"
        strokeDasharray={Math.PI * 60}
        strokeDashoffset={Math.PI * 60 * (1 - Math.min(1, value))}
        style={{ transition: "stroke-dashoffset 1s ease-out" }}
      />
      <g transform={`rotate(${Math.min(1, threshold) * 180 - 90} 75 80)`}>
        <line x1="75" y1="13" x2="75" y2="27" stroke="#0B1F33" strokeWidth="2" />
      </g>
      <text x="75" y="76" textAnchor="middle" fontSize="28" fontWeight="800" fill="#0B1F33" fontFamily="'Plus Jakarta Sans', sans-serif">
        {Math.round(shown)}%
      </text>
      <desc>{half}</desc>
    </svg>
  );
}

function Trend({ points }: { points: TimelinePoint[] }) {
  if (points.length < 2) return null;
  const w = 200;
  const h = 64;
  const max = Math.max(...points.map((p) => p.probability), 0.05) * 1.15;
  const x = (i: number) => (i / (points.length - 1)) * (w - 8) + 4;
  const y = (p: number) => h - 6 - (p / max) * (h - 14);
  const change = (points.at(-1)!.probability - points[0].probability) * 100;
  return (
    <figure style={{ margin: 0, display: "flex", flexDirection: "column", gap: 4 }}>
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Risk trend across ${points.length} updates`}>
        <polyline
          points={points.map((p, i) => `${x(i)},${y(p.probability)}`).join(" ")}
          fill="none" stroke="#1657C4" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round"
          strokeDasharray="900" style={{ animation: "line 1.8s ease-out both" }}
        />
        <circle cx={x(points.length - 1)} cy={y(points.at(-1)!.probability)} r="4" fill="#1657C4" stroke="#FFFFFF" strokeWidth="2" />
      </svg>
      <figcaption style={{ fontSize: 13, color: "#4B5B6E" }}>
        {Math.abs(change) < 0.5 ? "Steady since your first answer" : `${change > 0 ? "Up" : "Down"} ${Math.abs(change).toFixed(0)} points since your first answer`}
      </figcaption>
    </figure>
  );
}

/** The template's own chart, with real readings plotted on its scale. */
function GlucoseChart({ readings }: { readings: DashboardData["glucose_today"] }) {
  if (readings.length === 0) {
    return (
      <p style={{ margin: 0, padding: "40px 12px", textAlign: "center", fontSize: 15, color: "#4B5B6E", background: "#F5F7FA", borderRadius: 10 }}>
        No readings today yet. Add your first reading below.
      </p>
    );
  }
  // 180 mg/dL sits at y=74 and 70 at y=173, exactly as in the template.
  const y = (v: number) => Math.max(18, Math.min(196, 74 + (HIGH - v) * (99 / (HIGH - LOW))));
  const x = (i: number) => (readings.length === 1 ? 330 : 40 + (i / (readings.length - 1)) * 580);
  const peak = readings.reduce((a, b) => (b.value > a.value ? b : a));
  const peakIndex = readings.indexOf(peak);
  const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const low = Math.min(...readings.map((r) => r.value));
  const all = readings.every((r) => r.value >= LOW && r.value <= HIGH);

  return (
    <svg viewBox="0 0 660 230" role="img" style={{ width: "100%", height: "auto" }}
      aria-label={`Glucose readings today between ${Math.round(low)} and ${Math.round(peak.value)} mg/dL, ${all ? "all inside" : "not all inside"} the target range`}>
      <rect x="40" y="74" width="600" height="99" fill="#E3F4F1" />
      <line x1="40" y1="74" x2="640" y2="74" stroke="#0F766E" strokeWidth="1" strokeDasharray="4 4" />
      <line x1="40" y1="173" x2="640" y2="173" stroke="#0F766E" strokeWidth="1" strokeDasharray="4 4" />
      <line x1="40" y1="200" x2="640" y2="200" stroke="#B6C2D1" strokeWidth="1" />
      <text x="32" y="78" textAnchor="end" fontSize="12" fill="#4B5B6E" fontFamily="'Plus Jakarta Sans', sans-serif">180</text>
      <text x="32" y="177" textAnchor="end" fontSize="12" fill="#4B5B6E" fontFamily="'Plus Jakarta Sans', sans-serif">70</text>
      <polyline points={readings.map((r, i) => `${x(i)},${y(r.value)}`).join(" ")} fill="none" stroke="#1657C4" strokeWidth="2.5"
        strokeLinejoin="round" strokeLinecap="round" strokeDasharray="900" style={{ animation: "line 1.8s ease-out both" }} />
      {readings.length > 1 && (
        <>
          <circle cx={x(peakIndex)} cy={y(peak.value)} r="5" fill="#FFFFFF" stroke="#0B1F33" strokeWidth="2" />
          <text x={x(peakIndex)} y={y(peak.value) - 14} textAnchor="middle" fontSize="13" fontWeight="600" fill="#0B1F33" fontFamily="'Plus Jakarta Sans', sans-serif">
            {Math.round(peak.value)} at {time(peak.at)}
          </text>
        </>
      )}
      <g transform={`translate(${x(readings.length - 1)} ${y(readings.at(-1)!.value)})`}>
        <circle className="ring" r="6" fill="none" stroke="#1657C4" strokeWidth="2" />
        <circle r="5" fill="#1657C4" stroke="#FFFFFF" strokeWidth="2" />
      </g>
      <text x="40" y="220" fontSize="12" fill="#4B5B6E" fontFamily="'Plus Jakarta Sans', sans-serif">{time(readings[0].at)}</text>
      {readings.length > 1 && (
        <text x="620" y="220" textAnchor="middle" fontSize="12" fill="#4B5B6E" fontFamily="'Plus Jakarta Sans', sans-serif">{time(readings.at(-1)!.at)}</text>
      )}
    </svg>
  );
}

function AddReading() {
  const add = useAddGlucose();
  const [value, setValue] = useState("");
  const number = Number(value);
  const valid = value !== "" && number >= 20 && number <= 600;
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (valid) add.mutate({ value_mg_dl: number }, { onSuccess: () => setValue("") });
      }}
      style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10, order: 3 }}
    >
      <label htmlFor="glucose-entry" style={{ fontSize: 14, fontWeight: 600 }}>Add a reading</label>
      <input
        id="glucose-entry" type="number" inputMode="numeric" min={20} max={600} placeholder="e.g. 112"
        value={value} onChange={(e) => setValue(e.target.value)}
        style={{ width: 130, minHeight: 44, padding: "0 12px", borderRadius: 10, border: "1px solid #8493A6", font: "inherit", fontSize: 16 }}
      />
      <span style={{ fontSize: 14, color: "#4B5B6E" }}>mg/dL</span>
      <button type="submit" className="btn" disabled={!valid || add.isPending} style={{ ...button, minHeight: 44 }}>
        {add.isPending ? "Adding…" : "Add"}
      </button>
    </form>
  );
}

const h2: CSSProperties = { margin: 0, fontFamily: "'Plus Jakarta Sans', sans-serif", fontSize: 19, letterSpacing: "-0.01em" };
const button: CSSProperties = {
  display: "inline-flex", alignItems: "center", minHeight: 46, padding: "0 18px", borderRadius: 10,
  background: "#1657C4", color: "#FFFFFF", border: "none", font: "inherit", fontWeight: 600,
  fontSize: 15, textDecoration: "none", cursor: "pointer",
};
const smallButton: CSSProperties = {
  minHeight: 40, padding: "0 14px", borderRadius: 8, border: "1px solid #B6C2D1", background: "#FFFFFF",
  color: "#0B1F33", font: "inherit", fontSize: 14, fontWeight: 600, cursor: "pointer",
};
