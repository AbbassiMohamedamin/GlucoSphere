import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";

import { streamChat } from "@/api/chat";
import { useChatStatus, useExplanation, useWhatIf } from "@/api/hooks";
import type { ExplainDriver, Explanation, SimulatorLever } from "@/api/types";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { BAND_TEXT } from "@/lib/plain";
import { Markdownish } from "@/lib/markdown";
import { useCountUp } from "@/lib/motion";
import { DashboardCss } from "@/template/css";

const pct = (p: number) => `${Math.round(p * 100)}%`;
const points = (d: number) => `${d > 0 ? "+" : d < 0 ? "−" : ""}${Math.abs(d * 100).toFixed(1)} points`;

/** "Why my score": the explainable-AI view of the lifestyle risk model. */
export default function Explain() {
  const { data, isLoading, error } = useExplanation();

  return (
    <div style={{ fontFamily: "'Plus Jakarta Sans', system-ui, sans-serif", color: "#0B1F33", background: "#F5F7FA", minHeight: "100vh" }}>
      <PageStyle css={DashboardCss} />
      <TopBar />
      <main style={{ maxWidth: 1240, margin: "0 auto", padding: 32, display: "flex", flexDirection: "column", gap: 24 }}>
        <header style={{ display: "flex", flexDirection: "column", gap: 6, animation: "rise .5s both" }}>
          <h1 style={h1}>Why my score?</h1>
          <p style={{ margin: 0, fontSize: 15, color: "#4B5B6E", maxWidth: 720 }}>
            The risk score comes from an AI model. This page shows what it looked at, what moved your score,
            and what could bring it down. It explains the model, not your body: only a blood test can diagnose diabetes.
          </p>
        </header>

        {isLoading && <p role="status" style={{ color: "#4B5B6E" }}>Working out your explanation… this takes a few seconds.</p>}
        {error && <p role="alert" style={{ color: "#8E1626" }}>Could not explain your score right now. {error.message}</p>}
        {data && <Loaded data={data} />}
      </main>
    </div>
  );
}

function Loaded({ data }: { data: Explanation }) {
  const band = BAND_TEXT[data.band];
  const shown = useCountUp(data.probability * 100);
  const up = data.drivers.filter((d) => d.direction === "increases");
  const down = data.drivers.filter((d) => d.direction === "decreases");
  const unknown = data.drivers.filter((d) => d.direction === "unknown");

  return (
    <>
      {/* 1. The score in context */}
      <section style={{ ...card, display: "flex", flexWrap: "wrap", alignItems: "center", gap: 28, animation: "rise .5s .05s both" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 6, minWidth: 180 }}>
          <span style={{ fontSize: 14, color: "#4B5B6E" }}>Your risk score</span>
          <span style={{ fontSize: 56, fontWeight: 800, letterSpacing: "-0.02em", lineHeight: 1 }}>{Math.round(shown ?? 0)}%</span>
          <span style={{ alignSelf: "flex-start", padding: "4px 12px", borderRadius: 999, background: band.bg, color: band.fg, fontSize: 14, fontWeight: 700 }}>{band.label} risk</span>
        </div>
        <div style={{ flex: "1 1 420px", display: "flex", flexDirection: "column", gap: 14 }}>
          <Scale probability={data.probability} threshold={data.threshold} base={data.base_rate} />
          <p style={{ margin: 0, fontSize: 15, lineHeight: 1.55 }}>
            In the survey the model learned from, about <strong>{Math.round(data.base_rate * 100)} in 100</strong> adults had diabetes.
            Scores from <strong>{pct(data.threshold)}</strong> are marked high. That line is set low on purpose, so the model
            catches most people who have it, at the cost of some false alarms.
          </p>
          {data.missing.length > 0 && (
            <p style={{ margin: 0, fontSize: 14, color: "#4B5B6E" }}>
              Not answered yet, so the model assumed a typical value: {data.missing.join(", ")}.{" "}
              <Link to="/profile-bot" style={{ fontWeight: 600 }}>Answer them</Link>
            </p>
          )}
        </div>
      </section>

      {/* 2. Drivers */}
      <section data-tour="drivers" style={{ ...card, display: "flex", flexDirection: "column", gap: 16, animation: "rise .5s .1s both" }}>
        <SectionHead
          title="What moves your score"
          text={data.method === "shap"
            ? "Worked out for your answers with SHAP, a standard method that splits a prediction into each input's share. Longer bars had more influence."
            : "Your personal breakdown is unavailable, so this shows what matters most to the model in general."}
        />
        <div style={{ display: "flex", flexWrap: "wrap", gap: 24 }}>
          <DriverColumn title="Pushing your score up" tone="up" rows={up} empty="Nothing is pushing your score up much." />
          <DriverColumn title="Pulling your score down" tone="down" rows={down} empty="Nothing is pulling your score down much." />
        </div>
        {unknown.length > 0 && <DriverColumn title="Important for the model" tone="neutral" rows={unknown} empty="" />}
        <p style={{ margin: 0, fontSize: 13, color: "#4B5B6E" }}>
          Bars compare the inputs with each other; they are not percentage points. Grey labels mark answers you cannot change, like age or family history.
        </p>
      </section>

      {/* 3. Suggestions */}
      <section data-tour="suggestions" style={{ ...card, display: "flex", flexDirection: "column", gap: 14, animation: "rise .5s .15s both" }}>
        <SectionHead title="What could bring it down" text="Each change was tested on the model with all your other answers kept the same." />
        {data.suggestions.length === 0 ? (
          <p style={{ margin: 0, fontSize: 15, color: "#4B5B6E" }}>
            No single change we tested lowers your score noticeably. That is often good news: your habits are already near the healthy range.
          </p>
        ) : (
          <ol style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
            {data.suggestions.map((s, i) => (
              <li key={s.feature} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14, padding: "14px 16px", borderRadius: 12, background: i === 0 ? "#E3F4F1" : "#F5F7FA", border: `1px solid ${i === 0 ? "#9FD3CB" : "#E6EBF2"}`, animation: `rise .4s ${0.2 + i * 0.06}s both` }}>
                <span aria-hidden="true" style={{ width: 30, height: 30, borderRadius: "50%", display: "grid", placeItems: "center", background: "#0F766E", color: "#FFFFFF", fontWeight: 700, fontSize: 14 }}>{i + 1}</span>
                <span style={{ flex: "1 1 260px", display: "flex", flexDirection: "column", gap: 2 }}>
                  <strong style={{ fontSize: 15 }}>{s.action}</strong>
                  {s.current && <span style={{ fontSize: 13, color: "#4B5B6E" }}>Now: {s.current}</span>}
                </span>
                <span style={{ fontSize: 15, whiteSpace: "nowrap" }}>
                  {pct(data.probability)} → <strong>{pct(s.after)}</strong>{" "}
                  <span style={{ color: "#0F766E", fontWeight: 700 }}>({points(s.change)})</span>
                </span>
              </li>
            ))}
          </ol>
        )}
        {data.combined && (
          <p style={{ margin: 0, fontSize: 15 }}>
            All {data.combined.count} together: <strong>{pct(data.combined.after)}</strong>{" "}
            <span style={{ color: "#0F766E", fontWeight: 700 }}>({points(data.combined.change)})</span>.
          </p>
        )}
        {data.confounded.length > 0 && (
          <p style={{ margin: 0, padding: "12px 14px", borderRadius: 10, background: "#FDF0DF", color: "#5C2A04", fontSize: 14, lineHeight: 1.5 }}>
            <strong>Why some healthy changes are missing:</strong> for {data.confounded.map((c) => c.label.toLowerCase()).join(" and ")}, the
            model gives a <em>higher</em> score for the healthier choice. That is a known quirk of survey data: many people who already know they
            have diabetes have already changed their diet, lost weight or started blood pressure medicine, so the model links the healthier value with diabetes. It does not mean the less healthy choice is good for you.
          </p>
        )}
      </section>

      {/* 4. Simulator */}
      <Simulator data={data} />

      {/* 5. AI explanation in plain words */}
      <AiSummary data={data} />

      {/* 6. Model card */}
      <section data-tour="model" style={{ display: "flex", flexWrap: "wrap", gap: 24, animation: "rise .5s .3s both" }}>
        <div style={{ ...card, flex: "999 1 520px", display: "flex", flexDirection: "column", gap: 12 }}>
          <SectionHead title="How the model works" text="A short model card: what it is, what it learned from, and how far to trust it." />
          <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "minmax(140px, max-content) 1fr", gap: "10px 18px", fontSize: 15 }}>
            <Fact k="Model" v={data.model.kind} />
            <Fact k="Learned from" v={data.model.data} />
            <Fact k="It predicts" v={data.model.target} />
            <Fact k="It uses" v={data.model.inputs} />
            <Fact k="Explained with" v={data.model.explainer} />
          </dl>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
            <Stat value={data.model.auc != null ? data.model.auc.toFixed(2) : "—"} label="AUC on unseen people (1.0 is perfect, 0.5 is guessing)" />
            <Stat value={`${Math.round(data.model.recall * 100)} in 100`} label="people with diabetes it flags as high" />
            <Stat value={`${Math.round(data.model.precision * 100)} in 100`} label="people flagged high who really have it" />
          </div>
          <h3 style={{ margin: "8px 0 0", fontSize: 16 }}>Limits</h3>
          <ul style={{ margin: 0, paddingLeft: 20, display: "flex", flexDirection: "column", gap: 6, fontSize: 15, lineHeight: 1.5 }}>
            {data.model.limits.map((l) => <li key={l}>{l}</li>)}
          </ul>
        </div>
        <div style={{ ...card, flex: "1 1 320px", display: "flex", flexDirection: "column", gap: 12 }}>
          <SectionHead title="What matters most overall" text="Across everyone, not just you." />
          {data.global_importance.map((g, i) => (
            <div key={g.feature} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
                <span>{g.label}</span>
              </div>
              <span aria-hidden="true" style={{ height: 8, borderRadius: 999, background: "#E6EBF2", overflow: "hidden" }}>
                <span style={{ display: "block", height: "100%", width: `${g.value * 100}%`, background: "#1657C4", borderRadius: 999, animation: `grow 1s ${0.05 * i}s ease-out both` }} />
              </span>
            </div>
          ))}
          <p style={{ margin: 0, fontSize: 13, color: "#4B5B6E" }}>
            Eye photos are explained separately: the <Link to="/assistant">Assistant</Link> shows a heat map of where the eye model looked.
          </p>
        </div>
      </section>
    </>
  );
}

// --------------------------------------------------------------------------- //

function Scale({ probability, threshold, base }: { probability: number; threshold: number; base: number }) {
  // A 0-60% scale keeps the interesting region readable; higher scores pin to the end.
  const max = 0.6;
  const at = (p: number) => `${Math.min(100, (p / max) * 100)}%`;
  return (
    <div role="img" aria-label={`Your score ${pct(probability)}. High from ${pct(threshold)}. Survey average ${pct(base)}.`} style={{ position: "relative", paddingTop: 22, paddingBottom: 22 }}>
      <div style={{ height: 12, borderRadius: 999, background: `linear-gradient(90deg, #E3F4F1 0%, #E3F4F1 ${at(threshold * 0.5)}, #FDF0DF ${at(threshold * 0.5)}, #FDF0DF ${at(threshold)}, #FCEBED ${at(threshold)})` }} />
      {/* Average and threshold sit close together: label one leftwards, one rightwards. */}
      <Marker left={at(base)} label={`Survey average ${pct(base)}`} align="end" />
      <Marker left={at(threshold)} label={`High from ${pct(threshold)}`} align="start" dashed />
      <span style={{ position: "absolute", top: 0, left: at(probability), transform: "translateX(-50%)", fontSize: 13, fontWeight: 700, whiteSpace: "nowrap", transition: "left 1s ease-out" }}>You</span>
      <span style={{ position: "absolute", top: 18, left: at(probability), width: 20, height: 20, borderRadius: "50%", background: "#0B1F33", border: "3px solid #FFFFFF", boxShadow: "0 1px 4px rgba(11,31,51,.3)", transform: "translateX(-50%)", animation: "rise .6s .3s both" }} />
    </div>
  );
}

function Marker({ left, label, align, dashed }: { left: string; label: string; align: "start" | "end"; dashed?: boolean }) {
  return (
    <>
      <span style={{ position: "absolute", top: 16, left, height: 24, borderLeft: `2px ${dashed ? "dashed" : "solid"} #4B5B6E`, transform: "translateX(-1px)" }} />
      <span style={{ position: "absolute", top: 44, left, transform: align === "end" ? "translateX(calc(-100% - 6px))" : "translateX(6px)", fontSize: 12, color: "#4B5B6E", whiteSpace: "nowrap" }}>{label}</span>
    </>
  );
}

function DriverColumn({ title, tone, rows, empty }: { title: string; tone: "up" | "down" | "neutral"; rows: ExplainDriver[]; empty: string }) {
  const color = tone === "up" ? "#C2283A" : tone === "down" ? "#0F766E" : "#1657C4";
  return (
    <div style={{ flex: "1 1 340px", display: "flex", flexDirection: "column", gap: 12 }}>
      <h3 style={{ margin: 0, fontSize: 15, color, display: "flex", alignItems: "center", gap: 6 }}>
        <span aria-hidden="true">{tone === "up" ? "↑" : tone === "down" ? "↓" : "•"}</span>{title}
      </h3>
      {rows.length === 0 && <p style={{ margin: 0, fontSize: 14, color: "#4B5B6E" }}>{empty}</p>}
      {rows.map((d, i) => (
        <div key={d.feature} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 8, fontSize: 14 }}>
            <span style={{ fontWeight: 600, color: d.modifiable ? "#0B1F33" : "#4B5B6E" }}>
              {d.label}
              {!d.modifiable && <span style={{ fontWeight: 500 }}> (can't change)</span>}
            </span>
            <span style={{ color: "#4B5B6E" }}>
              {!d.answered ? "not answered: typical value assumed" : d.value ?? (d.derived_from.length ? `from ${d.derived_from.join(" + ").toLowerCase()}` : "")}
            </span>
          </div>
          <span aria-hidden="true" style={{ height: 10, borderRadius: 999, background: "#EEF2F7", overflow: "hidden" }}>
            <span style={{ display: "block", height: "100%", width: `${Math.max(4, d.strength * 100)}%`, background: color, opacity: d.answered ? 1 : 0.45, borderRadius: 999, animation: `grow .9s ${0.05 * i}s ease-out both` }} />
          </span>
        </div>
      ))}
    </div>
  );
}

function Simulator({ data }: { data: Explanation }) {
  const whatIf = useWhatIf();
  const start = Object.fromEntries(data.simulator.map((l) => [l.feature, l.current ?? defaultFor(l)]));
  const [values, setValues] = useState<Record<string, number>>(start);
  const timer = useRef<number>();

  const changed = Object.fromEntries(
    data.simulator.filter((l) => values[l.feature] !== (l.current ?? defaultFor(l))).map((l) => [l.feature, values[l.feature]]),
  );
  const changedKey = JSON.stringify(changed);

  useEffect(() => {
    window.clearTimeout(timer.current);
    if (changedKey === "{}") return;
    timer.current = window.setTimeout(() => whatIf.mutate(changed), 350);
    return () => window.clearTimeout(timer.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [changedKey]);

  const result = changedKey === "{}" ? null : whatIf.data;
  const after = result?.after ?? data.probability;
  const shown = useCountUp(after * 100, 500);
  const band = BAND_TEXT[result?.band ?? data.band];

  return (
    <section data-tour="simulator" style={{ ...card, display: "flex", flexDirection: "column", gap: 18, animation: "rise .5s .2s both" }}>
      <SectionHead title="Try it yourself" text="Change an answer to see what the model would say. Nothing is saved and your real score does not change." />
      <div style={{ display: "flex", flexWrap: "wrap", gap: 28, alignItems: "flex-start" }}>
        <div style={{ flex: "999 1 480px", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "18px 24px" }}>
          {data.simulator.map((lever) => (
            <LeverControl key={lever.feature} lever={lever} value={values[lever.feature]} onChange={(v) => setValues((all) => ({ ...all, [lever.feature]: v }))} />
          ))}
        </div>
        <aside aria-live="polite" style={{ flex: "1 1 240px", display: "flex", flexDirection: "column", gap: 10, padding: 20, borderRadius: 14, background: "#0B1F33", color: "#FFFFFF", position: "sticky", top: 16 }}>
          <span style={{ fontSize: 14, color: "#B8C7D9" }}>Model's score with these answers</span>
          <span style={{ fontSize: 48, fontWeight: 800, lineHeight: 1 }}>{Math.round(shown ?? 0)}%</span>
          <span style={{ alignSelf: "flex-start", padding: "3px 10px", borderRadius: 999, background: band.bg, color: band.fg, fontSize: 13, fontWeight: 700 }}>{band.label} risk</span>
          <span style={{ fontSize: 14, color: "#B8C7D9" }}>
            {whatIf.isPending ? "Recalculating…" : result
              ? `${points(result.change)} compared with your real score of ${pct(data.probability)}`
              : "Move a slider to start."}
          </span>
          {whatIf.error && <span role="alert" style={{ fontSize: 13, color: "#FF8A96" }}>{whatIf.error.message}</span>}
          <button type="button" className="sm" onClick={() => setValues(start)} disabled={changedKey === "{}"} style={{ alignSelf: "flex-start", minHeight: 40, padding: "0 14px", borderRadius: 8, border: "1px solid #2A4563", background: "transparent", color: "#FFFFFF", font: "inherit", fontSize: 14, fontWeight: 600, cursor: "pointer" }}>
            Reset to my answers
          </button>
        </aside>
      </div>
    </section>
  );
}

function defaultFor(lever: SimulatorLever): number {
  if (lever.kind === "yesno") return 2;
  return Math.round(((lever.min + lever.max) / 2) / lever.step) * lever.step;
}

function LeverControl({ lever, value, onChange }: { lever: SimulatorLever; value: number; onChange: (v: number) => void }) {
  const id = `sim-${lever.feature}`;
  const moved = value !== (lever.current ?? defaultFor(lever));
  if (lever.kind === "yesno") {
    return (
      <div role="group" aria-labelledby={id} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <span id={id} style={{ fontSize: 14, fontWeight: 600 }}>{lever.label}{moved && <Changed />}</span>
        <div style={{ display: "flex", gap: 8 }}>
          {[["Yes", 1], ["No", 2]].map(([label, code]) => (
            <button key={label} type="button" aria-pressed={value === code} onClick={() => onChange(code as number)}
              style={{ flex: 1, minHeight: 44, borderRadius: 10, font: "inherit", fontWeight: 600, cursor: "pointer", border: `1px solid ${value === code ? "#1657C4" : "#B6C2D1"}`, background: value === code ? "#1657C4" : "#FFFFFF", color: value === code ? "#FFFFFF" : "#0B1F33" }}>
              {label}
            </button>
          ))}
        </div>
      </div>
    );
  }
  return (
    <label htmlFor={id} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <span style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 14 }}>
        <span style={{ fontWeight: 600 }}>{lever.label}{moved && <Changed />}</span>
        <span><strong>{Number.isInteger(lever.step) ? Math.round(value) : value.toFixed(1)}</strong> {lever.unit}</span>
      </span>
      <input id={id} type="range" min={lever.min} max={lever.max} step={lever.step} value={value}
        onChange={(e) => onChange(Number(e.target.value))} style={{ width: "100%", accentColor: "#1657C4", minHeight: 28 }} />
      {!lever.answered && <span style={{ fontSize: 12, color: "#4B5B6E" }}>You have not answered this; starting from the middle.</span>}
    </label>
  );
}

function Changed() {
  return <span style={{ marginLeft: 6, padding: "1px 8px", borderRadius: 999, background: "#E8F0FC", color: "#1657C4", fontSize: 12, fontWeight: 600 }}>changed</span>;
}

function AiSummary({ data }: { data: Explanation }) {
  const { data: status } = useChatStatus();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setErr(null);
    setText("");
    const up = data.drivers.filter((d) => d.direction === "increases").slice(0, 4).map((d) => d.label);
    const down = data.drivers.filter((d) => d.direction === "decreases").slice(0, 3).map((d) => d.label);
    const best = data.suggestions.slice(0, 3).map((s) => `${s.action} (${points(s.change)})`);
    const prompt =
      `Explain my diabetes risk score to me in simple words, in under 150 words. ` +
      `My score is ${pct(data.probability)} (${data.band}); scores from ${pct(data.threshold)} are marked high. ` +
      `Pushing it up: ${up.join(", ") || "nothing major"}. Pulling it down: ${down.join(", ") || "nothing major"}. ` +
      `Changes that lower it in the model: ${best.join("; ") || "none found"}. ` +
      `Say what I can and cannot change, and remind me this is a screening score, not a diagnosis.`;
    try {
      await streamChat([{ role: "user", content: prompt }], { mode: "health", useProfile: false, page: "explain", onText: (t) => setText((all) => all + t), onReplace: setText });
    } catch (e) {
      setErr(e instanceof Error ? e.message : "The AI could not answer.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section style={{ ...card, display: "flex", flexDirection: "column", gap: 12, animation: "rise .5s .25s both" }}>
      <SectionHead title="Explain it in plain words" text="An AI model turns the results above into a short summary." />
      {!text && (
        <button type="button" className="btn" onClick={() => void run()} disabled={busy}
          style={{ alignSelf: "flex-start", minHeight: 46, padding: "0 18px", borderRadius: 10, background: "#1657C4", color: "#FFFFFF", border: "none", font: "inherit", fontWeight: 600, cursor: "pointer" }}>
          {busy ? "Writing…" : "Explain my score"}
        </button>
      )}
      <p style={{ margin: 0, fontSize: 13, color: "#4B5B6E" }}>
        {status?.llm
          ? "This sends your score and the factor names above (not your name or answers) to the AI service."
          : "No AI service is connected, so you will get a short answer from the reviewed health facts instead."}
      </p>
      {busy && !text && <span role="status" style={{ display: "inline-flex", gap: 5 }}><span className="gs-dot" /><span className="gs-dot" style={{ animationDelay: ".15s" }} /><span className="gs-dot" style={{ animationDelay: ".3s" }} /></span>}
      {text && <div style={{ margin: 0, padding: "14px 16px", borderRadius: 12, background: "#F5F7FA", border: "1px solid #DCE3EC", fontSize: 15, lineHeight: 1.6 }}><Markdownish text={text} /></div>}
      {text && !busy && (
        <button type="button" className="sm" onClick={() => void run()} style={{ alignSelf: "flex-start", minHeight: 40, padding: "0 14px", borderRadius: 8, border: "1px solid #B6C2D1", background: "#FFFFFF", font: "inherit", fontWeight: 600, cursor: "pointer" }}>
          Write it again
        </button>
      )}
      {err && <p role="alert" style={{ margin: 0, color: "#8E1626", fontSize: 14 }}>{err}</p>}
    </section>
  );
}

function SectionHead({ title, text }: { title: string; text: string }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <h2 style={h2}>{title}</h2>
      <p style={{ margin: 0, fontSize: 14, color: "#4B5B6E", lineHeight: 1.5 }}>{text}</p>
    </div>
  );
}

function Fact({ k, v }: { k: string; v: ReactNode }) {
  return (
    <>
      <dt style={{ color: "#4B5B6E" }}>{k}</dt>
      <dd style={{ margin: 0 }}>{v}</dd>
    </>
  );
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div style={{ flex: "1 1 160px", display: "flex", flexDirection: "column", gap: 4, padding: 14, borderRadius: 12, background: "#F5F7FA", border: "1px solid #E6EBF2" }}>
      <span style={{ fontSize: 24, fontWeight: 800 }}>{value}</span>
      <span style={{ fontSize: 13, color: "#4B5B6E", lineHeight: 1.4 }}>{label}</span>
    </div>
  );
}

const card: CSSProperties = {
  padding: 24, borderRadius: 14, background: "#FFFFFF", border: "1px solid #DCE3EC", boxShadow: "0 1px 2px rgba(11,31,51,0.05)",
};
const h1: CSSProperties = { margin: 0, fontFamily: "'Instrument Serif', serif", fontWeight: 400, fontSize: 46, lineHeight: 1.05, letterSpacing: "-0.01em" };
const h2: CSSProperties = { margin: 0, fontFamily: "'Plus Jakarta Sans', sans-serif", fontSize: 19, letterSpacing: "-0.01em" };
