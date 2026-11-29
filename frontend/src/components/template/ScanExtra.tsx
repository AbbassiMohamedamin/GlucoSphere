import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { authedObjectUrl } from "@/api/client";
import { useScanExplanation } from "@/api/hooks";
import type { Scan } from "@/api/types";
import { Icon, IconBadge, type IconName } from "@/components/template/Icons";
import { GRADE_NAMES } from "@/lib/plain";

const SHORT_GRADES: Record<string, string> = {
  No_DR: "No disease", Mild: "Mild", Moderate: "Moderate", Severe: "Severe", Proliferate_DR: "Advanced",
};

/** Fetch a protected image once, and free it only when the card unmounts. */
function useAuthedImage(path: string | null) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const made = useRef<string | null>(null);

  useEffect(() => {
    if (!path || made.current) return;
    let live = true;
    authedObjectUrl(path)
      .then((u) => {
        if (!live) return URL.revokeObjectURL(u);
        made.current = u;
        setUrl(u);
      })
      .catch(() => {
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
  }, [path]);

  // Revoke on unmount only. Revoking whenever the URL changed (the old bug)
  // freed the image the moment it arrived and left a broken picture.
  useEffect(() => () => {
    if (made.current) URL.revokeObjectURL(made.current);
  }, []);

  return { url, failed };
}

/** Heat map, grade-by-grade scores and a plain explanation under each scan result. */
export function ScanExtra({ scan, onExplain, busy }: { scan: Scan; onExplain: () => void; busy: boolean }) {
  const [show, setShow] = useState(false);
  const [more, setMore] = useState(false);
  const heat = useAuthedImage(show && scan.has_gradcam ? `/scans/${scan.id}/gradcam` : null);
  const photo = useAuthedImage(show ? `/scans/${scan.id}/image` : null);
  const explanation = useScanExplanation(more ? scan.id : null);
  const ex = explanation.data;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14, borderTop: "1px solid #E6EBF2", paddingTop: 14 }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {scan.has_gradcam && (
          <button type="button" className="opt" onClick={() => setShow(!show)} aria-expanded={show} style={chip(show)}>
            <Icon name="flame" size={16} color={show ? "#FFFFFF" : "#C2283A"} />
            {show ? "Hide heat map" : "Where the AI looked"}
          </button>
        )}
        <button type="button" className="opt" onClick={() => setMore(!more)} aria-expanded={more} style={chip(more)}>
          <Icon name="info" size={16} color={more ? "#FFFFFF" : "#1657C4"} />
          {more ? "Hide details" : "What does this mean?"}
        </button>
        <button type="button" className="opt" onClick={onExplain} disabled={busy} style={chip(false)}>
          <Icon name="chat" size={16} color="#1657C4" />
          Ask the assistant
        </button>
      </div>

      {show && (
        <figure style={{ margin: 0, display: "flex", flexDirection: "column", gap: 10, animation: "rise .35s both" }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10 }}>
            <Picture label="Your photo" url={photo.url} failed={photo.failed} alt="The eye photo you sent" />
            <Picture label="Where the AI looked" url={heat.url} failed={heat.failed}
              alt="Heat map over the photo: warm colours mark the areas that most affected the result" />
          </div>
          <figcaption style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 13, color: "#4B5B6E" }}>
            <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span>Less</span>
              <span aria-hidden="true" style={{ flex: 1, maxWidth: 220, height: 8, borderRadius: 999, background: "linear-gradient(90deg, #1E3A8A, #06B6D4, #84CC16, #FACC15, #EF4444)" }} />
              <span>More influence</span>
            </span>
            <span>
              This is <strong style={{ color: "#0B1F33" }}>Grad-CAM</strong>, an explainable-AI method that shows which areas the model
              relied on most. It shows where the AI looked, not where damage is.
            </span>
          </figcaption>
        </figure>
      )}

      {more && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14, animation: "rise .35s both" }}>
          <Section icon="layers" tint="#E8F0FC" ink="#1657C4" title="How sure the AI is about each grade">
            <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
              {scan.class_names.map((name, i) => {
                const top = i === scan.severity;
                return (
                  <div key={name} style={{ display: "grid", gridTemplateColumns: "minmax(110px, 150px) 1fr 42px", alignItems: "center", gap: 10, fontSize: 13.5 }}>
                    <span style={{ color: top ? "#0B1F33" : "#4B5B6E", fontWeight: top ? 700 : 500 }}>
                      {SHORT_GRADES[name] ?? GRADE_NAMES[name] ?? name}
                    </span>
                    <span aria-hidden="true" style={{ height: 8, borderRadius: 999, background: "#E6EBF2", overflow: "hidden" }}>
                      <span style={{ display: "block", height: "100%", width: `${scan.probabilities[i] * 100}%`, borderRadius: 999, background: top ? (scan.severity === 0 ? "#0F766E" : "#C2283A") : "#B6C2D1", animation: `grow .9s ${i * 0.05}s ease-out both` }} />
                    </span>
                    <span style={{ textAlign: "right", fontWeight: top ? 700 : 500 }}>{Math.round(scan.probabilities[i] * 100)}%</span>
                  </div>
                );
              })}
            </div>
          </Section>

          {explanation.isLoading && <span role="status" style={{ fontSize: 14, color: "#4B5B6E" }}>Loading the explanation…</span>}

          {ex?.what_it_means && (
            <Section icon="eye" tint="#E8F0FC" ink="#1657C4" title="What this grade means">
              <p style={para}>{ex.what_it_means}</p>
            </Section>
          )}

          {ex?.next_stage && (
            <Section icon="arrow" tint="#FDF0DF" ink="#8A3F06" title="What could come next">
              <p style={para}>
                Without care, the next stage is <strong style={{ color: "#0B1F33" }}>{ex.next_stage}</strong>.
                {ex.next_stage_description ? ` ${ex.next_stage_description}` : ""}
              </p>
            </Section>
          )}

          {ex && ex.your_drivers.length > 0 && (
            <Section icon="user" tint="#FCEBED" ink="#8E1626" title="Your risk factors linked to this">
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                {ex.your_drivers.map((d) => (
                  <span key={d.factor} style={{ padding: "4px 10px", borderRadius: 999, fontSize: 13, fontWeight: 600, background: d.modifiable ? "#FCEBED" : "#EEF2F7", color: d.modifiable ? "#8E1626" : "#4B5B6E" }}>
                    {d.factor}{d.modifiable ? "" : " (fixed)"}
                  </span>
                ))}
              </div>
            </Section>
          )}

          {ex && ex.what_you_can_do.length > 0 && (
            <Section icon="bulb" tint="#E3F4F1" ink="#0F766E" title="What helps">
              <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 6 }}>
                {ex.what_you_can_do.map((w) => (
                  <li key={w.code} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 14 }}>
                    <Icon name="check" size={18} color="#0F766E" />{w.name}
                  </li>
                ))}
              </ul>
            </Section>
          )}

          <p style={{ margin: 0, display: "flex", gap: 8, padding: "10px 12px", borderRadius: 10, background: "#F5F7FA", fontSize: 13, color: "#4B5B6E", lineHeight: 1.5 }}>
            <Icon name="info" size={16} color="#4B5B6E" style={{ marginTop: 2 }} />
            <span>
              The model is right about <strong style={{ color: "#0B1F33" }}>82%</strong> of the time on test photos, but it often mixes up
              neighbouring grades and tends to call mild disease moderate.
            </span>
          </p>
        </div>
      )}
    </div>
  );
}

function Picture({ label, url, failed, alt }: { label: string; url: string | null; failed: boolean; alt: string }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <span style={{ fontSize: 13, fontWeight: 600, color: "#4B5B6E" }}>{label}</span>
      <div style={{ position: "relative", aspectRatio: "1 / 1", borderRadius: 12, overflow: "hidden", background: "#0B1F33" }}>
        {url ? (
          <img src={url} alt={alt} style={{ width: "100%", height: "100%", objectFit: "cover", display: "block", animation: "rise .4s both" }} />
        ) : (
          <span role="status" style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: "#B8C7D9", fontSize: 13 }}>
            {failed ? "Could not load this image" : "Loading…"}
          </span>
        )}
      </div>
    </div>
  );
}

function Section({ icon, tint, ink, title, children }: { icon: IconName; tint: string; ink: string; title: string; children: ReactNode }) {
  return (
    <section style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
      <IconBadge name={icon} tint={tint} ink={ink} size={30} />
      <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 6 }}>
        <h4 style={{ margin: "4px 0 0", fontSize: 14.5, letterSpacing: "-0.01em" }}>{title}</h4>
        {children}
      </div>
    </section>
  );
}

const para: CSSProperties = { margin: 0, fontSize: 14, lineHeight: 1.55 };

const chip = (on: boolean): CSSProperties => ({
  display: "inline-flex", alignItems: "center", gap: 7, minHeight: 40, padding: "0 13px", borderRadius: 999,
  background: on ? "#1657C4" : "#FFFFFF", color: on ? "#FFFFFF" : "#0B1F33",
  border: `1px solid ${on ? "#1657C4" : "#B6C2D1"}`, font: "inherit", fontSize: 14, fontWeight: 600, cursor: "pointer",
  transition: "background .15s ease, color .15s ease",
});
