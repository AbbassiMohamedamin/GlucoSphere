import { useEffect, useRef, useState, type PointerEvent } from "react";
import "./pocket-pet.css";

type Point = { x: number; y: number };
const dockKey = "gs.pet.tucked";
const fit = (v: number, max: number) => Math.max(8, Math.min(v, max - 80));

function Cat({ asleep }: { asleep: boolean }) {
  return (
    <svg viewBox="0 0 80 76" aria-hidden="true" shapeRendering="crispEdges">
      <ellipse cx="40" cy="69" rx="24" ry="3" fill="#222a37" opacity=".18" />
      <g className="pet-cat" strokeLinejoin="round">
        <path className="pet-tail" d="M51 63h9v-4h5V47h-4v-8h4v-3h6v5h3v17h-4v7h-8v3H51z" fill="#344351" stroke="#172937" strokeWidth="2" />
        <path d="M20 43h33v5h5v10h3v8h-5v3H43v-4H29v4H16v-4h-2V54h3v-7h3z" fill="#354757" stroke="#172937" strokeWidth="2" />
        <path d="M23 49h19v6h-4v8H25v-6h-3zM17 64h10v4H17zm27 0h11v4H44z" fill="#fff0d8" />
        <g className="pet-head">
          <path d="M14 37V13h3V8h4l11 10h11L54 7h4v23h3v12h-4v6h-8v4H23v-3h-8v-6h-4v-6z" fill="#354757" stroke="#172937" strokeWidth="2.5" />
          <path d="M18 14l8 8h-8zm35 0v8h-7z" fill="#eea996" />
          <path d="M30 26h8v5h4v6h7v8h-6v4H26v-3h-7v-7h7v-5h4z" fill="#fff0d8" />
          {asleep ? <path d="M19 34h7m15 0h7" stroke="#172937" strokeWidth="3" /> :
            <g className="pet-eyes" fill="#172937"><path d="M20 29h6v8h-6zm21 0h6v8h-6z"/><path d="M20 29h2v2h-2zm21 0h2v2h-2z" fill="white"/></g>}
          <path d="M31 38h7l-3.5 4z" fill="#b85c61" />
          <path d="M34 42v2h-4m5 0h4" fill="none" stroke="#354757" strokeWidth="1.5" />
          <path d="M9 37l9 2m-10 4h10m32-5l12-2m-12 7h13" stroke="#263849" strokeWidth="1.5" />
          <path d="M18 48l15 3 20-4-2 6-13 3-7 9-5-10-8-3z" fill="#e45858" stroke="#793f46" strokeWidth="1.5" />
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
      <button ref={button} type="button" className="pet-button" aria-label={tucked ? "Wake Pip" : "Play with Pip"}
        title={tucked ? "Wake Pip" : "Pip · tap to play, drag to move"} aria-expanded={open}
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
        <span key={hops} className={hops && !tucked ? "pet-hop" : ""}><Cat asleep={tucked} /></span>
      </button>
      {open && <div className={'pet-controls' + (pos && pos.y < 135 ? ' below' : '')}
        style={pos && pos.x > innerWidth - 165 ? { right: 0, left: "auto" } : undefined}>
        <strong>Pip</strong>
        <button type="button" onClick={() => setHops(v => v + 1)}>Play fetch <span aria-hidden="true">↗</span></button>
        <button type="button" onClick={() => tuck(true)}>Tuck away</button>
      </div>}
      {open && hops > 1 && <i key={hops} className="pet-ball" aria-hidden="true" />}
    </div>
  );
}
