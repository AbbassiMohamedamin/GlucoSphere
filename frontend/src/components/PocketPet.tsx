import { useEffect, useRef, useState, type PointerEvent } from "react";
import "./pocket-pet.css";

type Point = { x: number; y: number };
const dockKey = "gs.pet.tucked";
const fit = (v: number, max: number) => Math.max(8, Math.min(v, max - 80));

function Glu({ asleep }: { asleep: boolean }) {
  return (
    <svg viewBox="-38 -83 78 99" aria-hidden="true" stroke="#30282a" strokeLinecap="round" strokeLinejoin="round">
      <ellipse cx="2" cy="10" rx="21" ry="3" fill="#30282a" opacity=".16" stroke="none" />
      <path d="M-9 -12l-2 17m19-17 4 17" fill="none" strokeWidth="4" />
      <g fill="#fff0c9" strokeWidth="2.6">
        <ellipse cx="-10" cy="6" rx="8" ry="3.8" />
        <ellipse cx="14" cy="6" rx="8" ry="3.8" />
      </g>
      <g className="pet-body">
        <path d="M-23 -28 Q-24 -39 -13 -53 Q-2 -65 0 -78 Q7 -66 20 -48 Q33 -26 19 -15 Q0 -1 -17 -15 Q-23 -20 -23 -28Z" fill="#ed5458" strokeWidth="3" />
        <path d="M-19 -29 Q-22 -42 -5 -58 Q-12 -45 -12 -35 Q-14 -28 -19 -29Z" fill="#ffaca0" stroke="none" />
        {asleep ? <path d="M-8 -33q4 4 9 0m3 0q4 4 9 0" fill="none" strokeWidth="2" /> :
          <g className="pet-eyes" strokeWidth="1.5" fill="#fffdf5">
            <ellipse cx="-3" cy="-33" rx="5.9" ry="6.2" />
            <ellipse cx="9" cy="-33" rx="5.9" ry="6.2" />
            <path d="M-1 -33v2m12-2v2" strokeWidth="3" />
          </g>}
        <path d={asleep ? "M0 -22q4 2 8 -1" : "M-1 -24q6 7 13 -2q-2 13 -13 2Z"} fill={asleep ? "none" : "#30282a"} strokeWidth="1.8" />
        <g fill="#fff0c9" strokeWidth="2.5">
          <path d="M-18 -27l-8 9" strokeWidth="4" />
          <ellipse cx="-26" cy="-18" rx="4.5" ry="4" />
          <g className="pet-hand"><path d="M20 -26l9 -7" strokeWidth="4" /><ellipse cx="30" cy="-34" rx="5" ry="4.5" /></g>
        </g>
      </g>
    </svg>
  );
}
export default function PocketPet() {
  const [tucked, setTucked] = useState(() => {
    try { return localStorage.getItem(dockKey) === "1"; } catch { return false; }
  });
  const [open, setOpen] = useState(false);
  const [hops, setHops] = useState(0);
  const [pos, setPos] = useState<Point | null>(null);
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
      <button ref={button} type="button" className="pet-button" aria-label={tucked ? "Wake Glu" : "Play with Glu"}
        title={tucked ? "Wake Glu" : "Glu · tap to play, drag to move"} aria-expanded={open}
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
        <span key={hops} className={hops && !tucked ? "pet-hop" : ""}><Glu asleep={tucked} /></span>
      </button>
      {open && <div className={'pet-controls' + (pos && pos.y < 135 ? ' below' : '')}
        style={pos && pos.x > innerWidth - 165 ? { right: 0, left: "auto" } : undefined}>
        <strong>Glu</strong>
        <button type="button" onClick={() => setHops(v => v + 1)}>Play fetch <span aria-hidden="true">↗</span></button>
        <button type="button" onClick={() => tuck(true)}>Tuck away</button>
      </div>}
      {open && hops > 1 && <i key={hops} className="pet-ball" aria-hidden="true" />}
    </div>
  );
}
