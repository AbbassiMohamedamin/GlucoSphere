import { useEffect } from "react";

/**
 * Mounts one page's CSS block, exactly as the template's standalone pages did.
 *
 * This is scoped rather than global on purpose: several template pages reuse
 * the same class names (`.bob`, `.ring`, `.draw`, `.flow`) with different
 * keyframes and durations. Concatenating them into one stylesheet would let
 * the last page loaded silently redefine every earlier page's animation.
 *
 * `body` styling lives here too, because the game page sets a dark background
 * (`#081A2E`) while every other page is `#F5F7FA`; unmounting restores it.
 */
export function PageStyle({ css }: { css: string }) {
  useEffect(() => {
    const element = document.createElement("style");
    element.setAttribute("data-page-style", "");
    element.textContent = css;
    document.head.appendChild(element);
    return () => {
      element.remove();
    };
  }, [css]);

  return null;
}
