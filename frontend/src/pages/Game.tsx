import { useRef } from "react";

import { useLeaderboard, useSubmitScore } from "@/api/hooks";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { useDcLogic } from "@/template/dcLogic";
import { GameCss } from "@/template/css";
import { GameLogic } from "@/template/Game.logic";
import { GameView } from "@/template/Game.view";

/** Bloodstream Run: the template's own game code, with scores saved to the server. */
export default function Game() {
  const submit = useSubmitScore();
  const { data: board } = useLeaderboard();
  const phase = useRef<unknown>("ready");
  const started = useRef(0);

  const { vals } = useDcLogic(GameLogic, (state) => {
    if (state.phase === "playing" && phase.current !== "playing") started.current = Date.now();
    if (state.phase === "over" && phase.current !== "over") {
      const score = Number(state.score) || 0;
      if (score > 0) {
        submit.mutate({ score, duration_seconds: Math.round((Date.now() - started.current) / 1000) });
      }
    }
    phase.current = state.phase;
  });

  const v = {
    ...vals,
    header: <TopBar />,
    leaderboard: (
      <section style={{ display: "flex", flexDirection: "column", gap: 10, padding: 24, borderRadius: 14, background: "#0F2740", border: "1px solid #2A4563", color: "#FFFFFF" }}>
        <h2 style={{ margin: 0, fontSize: 19, letterSpacing: "-0.01em" }}>Leaderboard</h2>
        {!board?.length ? (
          <p style={{ margin: 0, color: "#B8C7D9", fontSize: 15 }}>No scores yet. Be the first.</p>
        ) : (
          <ol style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column" }}>
            {board.slice(0, 10).map((row) => (
              <li
                key={`${row.rank}-${row.name}`}
                style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 0", borderTop: "1px solid #2A4563", fontWeight: row.is_me ? 700 : 500, color: row.is_me ? "#9FF0D0" : "#FFFFFF" }}
              >
                <span style={{ width: 28, color: "#B8C7D9" }}>{row.rank}</span>
                <span style={{ flex: 1 }}>{row.is_me ? `${row.name} (you)` : row.name}</span>
                <span>{row.score.toLocaleString()}</span>
              </li>
            ))}
          </ol>
        )}
        {submit.data && (
          <p role="status" style={{ margin: 0, fontSize: 14, color: "#B8C7D9" }}>
            Score saved. Your best: {submit.data.personal_best.toLocaleString()}.
          </p>
        )}
      </section>
    ),
  };

  return (
    <>
      <PageStyle css={GameCss} />
      <GameView v={v} />
    </>
  );
}
