import { useEffect, useRef, useState, type PointerEvent } from "react";
import "./pocket-pet.css";

type Point = { x: number; y: number };
const dockKey = "gs.pet.tucked";
const fit = (v: number, max: number) => Math.max(8, Math.min(v, max - 80));

export type Mood = "waiting" | "thinking" | "happy" | "phone" | "tired";
export function Glu({ asleep = false, mood }: { asleep?: boolean; mood: Mood }) {
  const resting = asleep || mood === "tired";
  return (
    <svg className={"glu-art glu-" + mood} viewBox="-43 -105 95 123" aria-hidden="true" stroke="#30282a" strokeLinecap="round" strokeLinejoin="round">
      <ellipse cx="2" cy="10" rx="21" ry="3" fill="#30282a" opacity=".16" stroke="none" />
      {mood === "tired" && <g className="glu-chair" strokeWidth="2.6" fill="#efbd80">
        <path d="M-19 -16v-23h5v23m0 8-3 20m29-20 4 20" />
        <rect x="-21" y="-16" width="41" height="7" rx="2" />
      </g>}
      <g className="glu-actor">
      <path d="M-9 -12l-2 17m19-17 4 17" fill="none" strokeWidth="4" />
      <g fill="#fff0c9" strokeWidth="2.6">
        <ellipse cx="-10" cy="6" rx="8" ry="3.8" />
        <ellipse cx="14" cy="6" rx="8" ry="3.8" />
      </g>
      <g className="pet-body">
        <path d="M-23 -28 Q-24 -39 -13 -53 Q-2 -65 0 -78 Q7 -66 20 -48 Q33 -26 19 -15 Q0 -1 -17 -15 Q-23 -20 -23 -28Z" fill="#ed5458" strokeWidth="3" />
        <path d="M-19 -29 Q-22 -42 -5 -58 Q-12 -45 -12 -35 Q-14 -28 -19 -29Z" fill="#ffaca0" stroke="none" />
        {resting ? <path d="M-8 -33q4 4 9 0m3 0q4 4 9 0" fill="none" strokeWidth="2" /> :
          <g className="pet-eyes" strokeWidth="1.5" fill="#fffdf5">
            <ellipse cx="-3" cy="-33" rx="5.9" ry="6.2" />
            <ellipse cx="9" cy="-33" rx="5.9" ry="6.2" />
            <path d="M-1 -33v2m12-2v2" strokeWidth="3" />
          </g>}
        <path d={resting ? "M0 -22q4 2 8 -1" : "M-1 -24q6 7 13 -2q-2 13 -13 2Z"} fill={resting ? "none" : "#30282a"} strokeWidth="1.8" />
        <g fill="#fff0c9" strokeWidth="2.5">
          <path d="M-18 -27l-8 9" strokeWidth="4" />
          <ellipse cx="-26" cy="-18" rx="4.5" ry="4" />
          <g className="pet-hand"><path d="M20 -26l9 -7" strokeWidth="4" /><ellipse cx="30" cy="-34" rx="5" ry="4.5" /></g>
        </g>
      </g>
      </g>
      {mood === "thinking" && <g fill="#fff4d6" strokeWidth="1.6">
        <circle cx="17" cy="-68" r="2.5"/><circle cx="24" cy="-75" r="4"/>
        <path d="M21 -81q-8 -7 1 -12q2 -9 11 -6q9 -4 13 4q9 8 -2 14z"/>
        <path className="glu-dots" d="M26 -89h1m6 0h1m6 0h1" strokeWidth="2.8"/>
      </g>}
      {mood === "phone" && <g className="glu-phone" transform="rotate(9 27 -36)">
        <rect x="20" y="-50" width="14" height="24" rx="3" fill="#37425a" strokeWidth="2"/>
        <rect x="22" y="-46" width="10" height="14" rx="1" fill="#97e3d4" stroke="none"/>
        <path className="glu-signal" d="M29 -55q5 -2 9 2m-11 -7q8 -4 15 3" fill="none" strokeWidth="2"/>
      </g>}
    </svg>
  );
}
export default function PocketPet({ mood, guideOpen, onAsk }: { mood: Mood; guideOpen: boolean; onAsk: () => void }) {
  const [idle, setIdle] = useState<Mood>("waiting");
  const [tucked, setTucked] = useState(() => {
    try { return localStorage.getItem(dockKey) === "1"; } catch { return false; }
  });
  const [open, setOpen] = useState(false);
  const [hops, setHops] = useState(0);
  const [pos, setPos] = useState<Point | null>(null);
  useEffect(() => {
    setIdle("waiting");
    if (tucked || open || guideOpen || mood !== "waiting") return;
    const phone = window.setTimeout(() => setIdle("phone"), 9000);
    const chair = window.setTimeout(() => setIdle("tired"), 18000);
    return () => { clearTimeout(phone); clearTimeout(chair); };
  }, [tucked, open, guideOpen, mood, pos]);
  const wrap = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const drag = useRef<{ origin: Point; start: Point; moved: boolean } | null>(null);
  const suppressClick = useRef(false);

  useEffect(() => {
    const resize = () => setPos(p => p && ({ x: fit(p.x, innerWidth), y: fit(p.y, innerHeight) }));
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);
  useEffect(() => {
    if (!open) return;
    const outside = (e: globalThis.PointerEvent) => {
      if (!wrap.current?.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setOpen(false); button.current?.focus(); }
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  function tuck(value: boolean) {
    setTucked(value); setOpen(false); setPos(null);
    try { localStorage.setItem(dockKey, value ? "1" : "0"); } catch { /* session-only */ }
    button.current?.focus();
  }
  function move(e: PointerEvent<HTMLButtonElement>) {
    const d = drag.current;
    if (!d || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const dx = e.clientX - d.start.x, dy = e.clientY - d.start.y;
    if (!d.moved && Math.hypot(dx, dy) < 6) return;
    d.moved = true; suppressClick.current = true; setOpen(false);
    setPos({ x: fit(d.origin.x + dx, innerWidth), y: fit(d.origin.y + dy, innerHeight) });
  }

  return (
    <div ref={wrap} className={'pocket-pet' + (tucked ? ' tucked' : '')}
      style={pos ? { left: pos.x, top: pos.y, bottom: "auto" } : undefined}>
      <button ref={button} type="button" className="pet-button" aria-label={tucked ? "Wake Glu" : "Ask or play with Glu"}
        title={tucked ? "Wake Glu" : "Glu · tap for help, drag to move"} aria-expanded={open}
        onPointerDown={e => {
          suppressClick.current = false;
          if (tucked || !e.isPrimary || e.button !== 0) return;
          const rect = e.currentTarget.getBoundingClientRect();
          drag.current = { start: { x: e.clientX, y: e.clientY }, origin: { x: rect.left, y: rect.top }, moved: false };
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={move} onLostPointerCapture={() => { drag.current = null; }}
        onClick={e => {
          if (e.detail && suppressClick.current) return;
          if (tucked) tuck(false);
          else { setOpen(!open); setHops(v => v + 1); }
        }}>
        <span key={hops} className={hops && !tucked ? "pet-hop" : ""}><Glu asleep={tucked} mood={tucked ? "waiting" : mood === "waiting" ? idle : mood} /></span>
      </button>
      {open && <div className={'pet-controls' + (pos && pos.y < 180 ? ' below' : '')}
        style={pos && pos.x > innerWidth - 165 ? { right: 0, left: "auto" } : undefined}>
        <strong>Glu</strong>
        <button type="button" onClick={() => { setOpen(false); onAsk(); }}>Ask Glu</button>
        <button type="button" onClick={() => setHops(v => v + 1)}>Play fetch <span aria-hidden="true">↗</span></button>
        <button type="button" onClick={() => tuck(true)}>Tuck away</button>
      </div>}
      {open && hops > 1 && <i key={hops} className="pet-ball" aria-hidden="true" />}
    </div>
  );
}
