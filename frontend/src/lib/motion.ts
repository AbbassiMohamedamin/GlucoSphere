import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";

const reduced = () =>
  typeof window !== "undefined" &&
  window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Count a number up from zero when it first appears. */
export function useCountUp(target: number | null | undefined, ms = 900): number | null {
  const [value, setValue] = useState<number | null>(target ?? null);
  const from = useRef(0);

  useEffect(() => {
    if (target == null) return setValue(null);
    if (reduced()) return setValue(target);
    const start = performance.now();
    const origin = from.current;
    let frame = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      const eased = 1 - (1 - t) ** 3;
      setValue(origin + (target - origin) * eased);
      if (t < 1) frame = requestAnimationFrame(tick);
      else from.current = target;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, ms]);

  return value;
}

/**
 * Fade cards in as they scroll into view, on every page.
 *
 * Content is only hidden once JavaScript has run and motion is allowed, so a
 * reduced-motion user or a failed script never sees an empty page.
 */
export function useScrollReveal(): void {
  const { pathname } = useLocation();
  useEffect(() => {
    if (reduced() || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            entry.target.classList.add("gs-in");
            observer.unobserve(entry.target);
          }
        }
      },
      { rootMargin: "0px 0px -40px 0px" },
    );
    const timer = window.setTimeout(() => {
      const targets = document.querySelectorAll<HTMLElement>(
        "main > section, main > div > section, main > div > aside, main article, " +
          "#features, main > section > div",
      );
      targets.forEach((el) => {
        const box = el.getBoundingClientRect();
        if (box.top < window.innerHeight) return; // already visible: leave it
        el.classList.add("gs-reveal");
        observer.observe(el);
      });
    }, 60);
    return () => {
      window.clearTimeout(timer);
      observer.disconnect();
    };
  }, [pathname]);
}
