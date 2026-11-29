import { useState, type CSSProperties, type ReactNode } from "react";

import { useCheckQuiz, useNewRound, useQuizThemes, useSubmitQuiz } from "@/api/hooks";
import { apiUrl } from "@/api/client";
import type { QuizCheck, QuizRound } from "@/api/types";
import { Icon, IconBadge, type IconName } from "@/components/template/Icons";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { QuizCss } from "@/template/css";
import { QuizView } from "@/template/Quiz.view";

const HEARTS = 3;
const BASE: Record<string, number> = { easy: 80, medium: 100, hard: 150 };
const TINTS = ["#E3F4F1", "#FCEBED", "#E8F0FC", "#FDF0DF"];
const WIN = ["Correct. The sugar devil backs off.", "Nailed it! Your glucose stays steady.", "Spot on. That's one for you.", "Yes! The devil didn't see that coming."];
const LOSE = ["Not quite. The sugar devil takes this one.", "Oops. The devil grins and steals a heart.", "Close, but no. Read why below.", "The devil scores this time. Learn the trick below."];
const LOADING = ["The AI is writing brand-new questions…", "Checking them against reviewed facts…", "Hiding a plot twist somewhere…", "Waking up the sugar devil…"];

type Stage = "lobby" | "loading" | "playing" | "finished";
interface Answer { id: string; prompt: string; options: string[]; chosen: number; result: QuizCheck; points: number }

const comboFor = (streak: number) => (streak >= 5 ? 3 : streak >= 3 ? 2 : 1);
const pick = <T,>(list: T[], seed: number) => list[seed % list.length];

export default function Quiz() {
  const { data: meta } = useQuizThemes();
  const newRound = useNewRound();
  const check = useCheckQuiz();
  const submit = useSubmitQuiz();

  const [theme, setTheme] = useState("surprise");
  const [difficulty, setDifficulty] = useState("medium");
  const [stage, setStage] = useState<Stage>("lobby");
  const [round, setRound] = useState<QuizRound | null>(null);
  const [i, setI] = useState(0);
  const [picked, setPicked] = useState(-1);
  const [result, setResult] = useState<QuizCheck | null>(null);
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [points, setPoints] = useState(0);
  const [hearts, setHearts] = useState(HEARTS);
  const [streak, setStreak] = useState(0);
  const [bestStreak, setBestStreak] = useState(0);
  const [gained, setGained] = useState(0);
  const [bet, setBet] = useState<"offer" | "yes" | "no" | null>(null);
  const [tick, setTick] = useState(0);

  const qs = round?.questions ?? [];
  const q = qs[i];
  const answered = result != null;
  const last = i === qs.length - 1;
  const correct = result?.correct ?? false;

  function start() {
    setStage("loading");
    setTick(0);
    const timer = window.setInterval(() => setTick((t) => t + 1), 1400);
    newRound.mutate(
      { theme, difficulty },
      {
        onSuccess: (r) => {
          setRound(r);
          setI(0); setPicked(-1); setResult(null); setAnswers([]);
          setPoints(0); setHearts(HEARTS); setStreak(0); setBestStreak(0); setBet(null);
          setStage(r.questions.length ? "playing" : "lobby");
        },
        onError: () => setStage("lobby"),
        onSettled: () => window.clearInterval(timer),
      },
    );
  }

  function choose(idx: number) {
    if (!q || picked >= 0 || bet === "offer") return;
    setPicked(idx);
    check.mutate(
      { question_id: q.id, chosen_index: idx },
      {
        onSuccess: (r) => {
          setResult(r);
          let earned = 0;
          if (r.correct) {
            const run = streak + 1;
            earned = (BASE[q.difficulty ?? "medium"] ?? 100) * comboFor(run) * (q.is_plot_twist ? 2 : 1);
            setStreak(run);
            setBestStreak((b) => Math.max(b, run));
          } else {
            setStreak(0);
            setHearts((h) => h - 1);
          }
          let total = points + earned;
          if (last && bet === "yes") total = r.correct ? total * 2 : 0;
          setGained(total - points);
          setPoints(total);
          setAnswers((a) => [...a, { id: q.id, prompt: q.prompt, options: q.options, chosen: idx, result: r, points: total - points }]);
        },
        onError: () => setPicked(-1),
      },
    );
  }

  function next() {
    const out = hearts <= 0;
    if (last || out) {
      setStage("finished");
      submit.mutate(answers.map((a) => ({ question_id: a.id, chosen_index: a.chosen })));
      return;
    }
    const nextIndex = i + 1;
    setI(nextIndex);
    setPicked(-1);
    setResult(null);
    // Plot twist number two: a double-or-nothing offer before the final question.
    if (nextIndex === qs.length - 1 && points > 0) setBet("offer");
  }

  const playing = stage === "playing" && Boolean(q);
  const look = q ? TINTS[i % TINTS.length] : TINTS[0];
  const photo = q?.image_url ? apiUrl(q.image_url) : undefined;
  const outOfHearts = hearts <= 0;

  const v = {
    header: <TopBar />,
    subtitle: meta?.ai
      ? "New questions every round, written by AI from reviewed health facts. Watch out for the plot twist."
      : "Learn about diabetes one question at a time.",
    scoreLabel: points.toLocaleString(),
    steps: (playing || stage === "finished" ? qs : []).map((_, idx) => {
      const a = answers[idx];
      return { key: idx, bg: a ? (a.result.correct ? "#0F766E" : "#C2283A") : idx === i && playing ? "#8DB8FF" : "#DCE3EC" };
    }),
    hud: playing || stage === "finished" ? (
      <Hud hearts={hearts} streak={streak} engine={round?.engine ?? "bank"} theme={meta?.themes.find((t) => t.key === round?.theme)?.label ?? ""} />
    ) : null,
    lobby: stage === "lobby" || stage === "loading" ? (
      <Lobby
        meta={meta} theme={theme} setTheme={setTheme} difficulty={difficulty} setDifficulty={setDifficulty}
        loading={stage === "loading"} message={pick(LOADING, tick)} onStart={start}
        error={newRound.error?.message}
      />
    ) : null,
    playing,
    finished: stage === "finished",
    answered,
    banner: q ? <Banner plotTwist={q.is_plot_twist} answered={answered} bet={bet} last={last} points={points} onBet={(yes) => setBet(yes ? "yes" : "no")} /> : null,
    stepLabel: `${q?.kind === "myth" ? "Myth or fact?" : `Question ${i + 1} of ${qs.length}`}`,
    q: q
      ? {
          topic: q.category,
          text: q.prompt,
          why: result?.explanation ?? "",
          tint: !answered ? look : correct ? "#E3F4F1" : "#FCEBED",
          media: !answered && photo ? <img src={photo} alt="" style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", animation: "gs-zoom .5s both" }} /> : null,
          isFood: !answered && !photo && i % 3 === 0,
          isLow: !answered && !photo && i % 3 === 1,
          isTest: !answered && !photo && i % 3 === 2,
          isDevil: answered && !correct,
          isWin: answered && correct,
          options: q.options.map((label, idx) => {
            let bg = "#FFFFFF", border = "#8493A6", bw = "1px", mark = "", markColor = "#0B1F33";
            if (answered) {
              if (idx === result!.correct_index) { bg = "#E3F4F1"; border = "#0F766E"; bw = "2px"; mark = "Correct answer"; markColor = "#0B5C56"; }
              else if (idx === picked) { bg = "#FCEBED"; border = "#C2283A"; bw = "2px"; mark = "Your answer"; markColor = "#8E1626"; }
              else border = "#B6C2D1";
            } else if (idx === picked) {
              border = "#1657C4"; bw = "2px"; mark = "Checking…";
            }
            return { key: idx, label, bg, border, bw, mark, markColor, pick: () => choose(idx) };
          }),
        }
      : { options: [] },
    verdict: correct ? pick(WIN, i + answers.length) : pick(LOSE, i + answers.length),
    explain: result && q ? <Explain q={q} result={result} picked={picked} gained={gained} streak={streak} outOfHearts={outOfHearts} /> : null,
    next,
    nextLabel: last || outOfHearts ? "See my results" : "Next question",
    finishNote: outOfHearts
      ? "Plot twist: the sugar devil took all your hearts. Read the review below and try a new round."
      : bet === "yes" && answers.length === qs.length
        ? answers[answers.length - 1].result.correct
          ? `Double or nothing paid off! You answered ${answers.filter((a) => a.result.correct).length} of ${qs.length} correctly.`
          : "Double or nothing... and the sugar devil took it all. Bold move. Read why below."
        : `You answered ${answers.filter((a) => a.result.correct).length} of ${qs.length} correctly. Come back tomorrow to keep your streak.`,
    review: stage === "finished" ? <Review answers={answers} bestStreak={bestStreak} streakDays={submit.data?.streak_days} /> : null,
    restart: () => {
      setStage("lobby");
      setRound(null);
    },
    restartLabel: "New round",
  };

  return (
    <>
      <PageStyle css={QuizCss} />
      <QuizView v={v} />
    </>
  );
}

// --------------------------------------------------------------------------- //

function Hud({ hearts, streak, engine, theme }: { hearts: number; streak: number; engine: string; theme: string }) {
  const combo = comboFor(streak);
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
      <span aria-label={`${hearts} of ${HEARTS} hearts left`} style={{ ...pill, gap: 4 }}>
        {Array.from({ length: HEARTS }, (_, k) => (
          <span key={`${k}-${k < hearts}`} style={{ display: "inline-flex", animation: k >= hearts ? "gs-heart-lost .6s both" : undefined }}>
            <Icon name="heart" size={18} color={k < hearts ? "#C2283A" : "#B6C2D1"} style={{ fill: k < hearts ? "#C2283A" : "none" }} />
          </span>
        ))}
      </span>
      <span style={{ ...pill, background: combo > 1 ? "#FDF0DF" : "#FFFFFF", color: combo > 1 ? "#8A3F06" : "#4B5B6E" }} className={combo > 1 ? "gs-glow" : undefined}>
        <Icon name="flame" size={16} color={combo > 1 ? "#C2283A" : "#8493A6"} />
        {combo > 1 ? `Combo x${combo}` : streak > 0 ? `${streak} in a row` : "No combo yet"}
      </span>
      {theme && <span style={pill}><Icon name="layers" size={16} color="#1657C4" />{theme}</span>}
      <span style={{ ...pill, marginLeft: "auto", background: engine === "ai" ? "#E8F0FC" : "#EEF2F7", color: engine === "ai" ? "#1657C4" : "#4B5B6E" }}>
        <Icon name={engine === "ai" ? "spark" : "check"} size={16} />
        {engine === "ai" ? "AI-written round" : "Reviewed questions"}
      </span>
    </div>
  );
}

function Lobby(props: {
  meta: ReturnType<typeof useQuizThemes>["data"];
  theme: string; setTheme: (t: string) => void;
  difficulty: string; setDifficulty: (d: string) => void;
  loading: boolean; message: string; onStart: () => void; error?: string;
}) {
  const { meta, theme, setTheme, difficulty, setDifficulty, loading, message, onStart, error } = props;
  if (loading) {
    return (
      <section role="status" style={{ ...card, alignItems: "center", textAlign: "center", padding: "48px 24px", gap: 18, animation: "rise .4s both" }}>
        <span className="gs-bob" style={{ display: "inline-flex" }}><IconBadge name="spark" tint="#E8F0FC" ink="#1657C4" size={64} /></span>
        <strong style={{ fontSize: 20 }}>{message}</strong>
        <span style={{ display: "inline-flex", gap: 6 }}>
          <span className="gs-dot" /><span className="gs-dot" style={{ animationDelay: ".15s" }} /><span className="gs-dot" style={{ animationDelay: ".3s" }} />
        </span>
      </section>
    );
  }
  return (
    <section style={{ ...card, gap: 20, animation: "rise .4s both" }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <h2 style={{ margin: 0, fontSize: 22, letterSpacing: "-0.01em" }}>Pick your round</h2>
        <p style={{ margin: 0, fontSize: 15, color: "#4B5B6E" }}>
          6 questions, 3 hearts. Answer in a row for a combo, find the plot twist for double points,
          and decide if you dare to go double or nothing on the final question.
        </p>
      </div>
      <div role="radiogroup" aria-label="Theme" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 10 }}>
        {(meta?.themes ?? [{ key: "surprise", label: "Surprise me", icon: "spark" }]).map((t, k) => {
          const on = t.key === theme;
          return (
            <button key={t.key} type="button" role="radio" aria-checked={on} onClick={() => setTheme(t.key)} className="lift"
              style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 10, padding: 16, borderRadius: 14, cursor: "pointer", font: "inherit", textAlign: "left", background: on ? "#0B1F33" : "#FFFFFF", color: on ? "#FFFFFF" : "#0B1F33", border: `1px solid ${on ? "#0B1F33" : "#DCE3EC"}`, animation: `rise .35s ${k * 0.04}s both` }}>
              <IconBadge name={(t.icon as IconName) ?? "spark"} tint={on ? "#1E3A5F" : "#E8F0FC"} ink={on ? "#8DB8FF" : "#1657C4"} size={36} />
              <strong style={{ fontSize: 15 }}>{t.label}</strong>
            </button>
          );
        })}
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12 }}>
        <span style={{ fontSize: 14, fontWeight: 600 }}>Difficulty</span>
        <div role="radiogroup" aria-label="Difficulty" style={{ display: "inline-flex", padding: 4, borderRadius: 12, background: "#EEF2F7", gap: 4 }}>
          {(meta?.difficulties ?? ["easy", "medium", "hard"]).map((d) => (
            <button key={d} type="button" role="radio" aria-checked={d === difficulty} onClick={() => setDifficulty(d)}
              style={{ minHeight: 40, padding: "0 16px", borderRadius: 9, border: "none", font: "inherit", fontWeight: 600, cursor: "pointer", background: d === difficulty ? "#FFFFFF" : "transparent", color: d === difficulty ? "#0B1F33" : "#4B5B6E", boxShadow: d === difficulty ? "0 1px 3px rgba(11,31,51,.12)" : "none" }}>
              {d[0].toUpperCase() + d.slice(1)}
            </button>
          ))}
        </div>
        <button type="button" className="btn" onClick={onStart}
          style={{ marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 8, minHeight: 50, padding: "0 24px", borderRadius: 10, background: "#1657C4", color: "#FFFFFF", border: "none", font: "inherit", fontSize: 16, fontWeight: 700, cursor: "pointer" }}>
          Start round <Icon name="arrow" size={18} />
        </button>
      </div>
      {error && <p role="alert" style={{ margin: 0, color: "#8E1626", fontSize: 14 }}>{error}</p>}
      <p style={{ margin: 0, fontSize: 13, color: "#4B5B6E", display: "flex", gap: 6, alignItems: "flex-start" }}>
        <Icon name="info" size={16} color="#4B5B6E" style={{ marginTop: 1 }} />
        {meta?.ai
          ? "Questions are written by AI from the platform's reviewed health facts and checked before you see them. AI can still make mistakes; it is a learning game, not medical advice."
          : "No AI service is connected, so rounds use the reviewed question bank."}
      </p>
    </section>
  );
}

function Banner({ plotTwist, answered, bet, last, points, onBet }: { plotTwist: boolean; answered: boolean; bet: string | null; last: boolean; points: number; onBet: (yes: boolean) => void }) {
  if (last && bet === "offer") {
    return (
      <div className="gs-twist" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14, padding: "16px 18px", borderRadius: 14, background: "#0B1F33", color: "#FFFFFF" }}>
        <IconBadge name="flame" tint="#3A1520" ink="#FF8A96" size={44} />
        <div style={{ flex: "1 1 240px", display: "flex", flexDirection: "column", gap: 2 }}>
          <strong style={{ fontSize: 18 }}>Plot twist: double or nothing?</strong>
          <span style={{ fontSize: 14, color: "#B8C7D9" }}>Bet your {points.toLocaleString()} points on the final question. Right doubles them. Wrong loses them all.</span>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button type="button" onClick={() => onBet(true)} style={{ ...betButton, background: "#C2283A", color: "#FFFFFF", border: "none" }}>I dare</button>
          <button type="button" onClick={() => onBet(false)} style={{ ...betButton, background: "transparent", color: "#FFFFFF", border: "1px solid #2A4563" }}>Keep my points</button>
        </div>
      </div>
    );
  }
  if (last && bet === "yes" && !answered) {
    return <Strip tone="danger" icon="flame" text="Double or nothing is on. Choose carefully." />;
  }
  if (plotTwist && !answered) {
    return (
      <div className="gs-twist" style={{ display: "flex", alignItems: "center", gap: 12, padding: "12px 16px", borderRadius: 12, background: "linear-gradient(90deg, #8E1626, #C2283A)", color: "#FFFFFF" }}>
        <Icon name="alert" size={22} color="#FFFFFF" />
        <span><strong style={{ fontSize: 17, letterSpacing: "0.04em" }}>PLOT TWIST</strong> · the obvious answer is a trap. Double points.</span>
      </div>
    );
  }
  return null;
}

function Strip({ tone, icon, text }: { tone: "danger"; icon: IconName; text: string }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "10px 14px", borderRadius: 12, background: tone === "danger" ? "#FCEBED" : "#E8F0FC", color: "#8E1626", fontWeight: 600 }}>
      <Icon name={icon} size={18} color="#C2283A" />{text}
    </div>
  );
}

/** After each answer: points, a reason for every option, the twist fact and the source. */
function Explain({ q, result, picked, gained, streak, outOfHearts }: { q: QuizRound["questions"][number]; result: QuizCheck; picked: number; gained: number; streak: number; outOfHearts: boolean }) {
  const reasons = result.option_explanations;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
        {gained > 0 && <span style={{ ...pill, animation: "gs-zoom .45s both", background: "#E3F4F1", color: "#0B5C56", fontWeight: 800 }}>+{gained.toLocaleString()} points</span>}
        {gained < 0 && <span style={{ ...pill, background: "#FCEBED", color: "#8E1626", fontWeight: 800 }}>{gained.toLocaleString()} points</span>}
        {result.correct && comboFor(streak) > 1 && <span style={{ ...pill, background: "#FDF0DF", color: "#8A3F06" }}><Icon name="flame" size={14} color="#C2283A" />Combo x{comboFor(streak)}</span>}
        {result.is_plot_twist && <span style={{ ...pill, background: "#FCEBED", color: "#8E1626" }}><Icon name="alert" size={14} color="#C2283A" />Plot twist {result.correct ? "solved: x2" : "trap"}</span>}
        {!result.correct && <span style={{ ...pill, background: "#FCEBED", color: "#8E1626" }}><Icon name="heart" size={14} color="#C2283A" />{outOfHearts ? "No hearts left" : "Lost a heart"}</span>}
      </div>

      {reasons && reasons.length === q.options.length && (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <strong style={{ fontSize: 14, display: "flex", alignItems: "center", gap: 6 }}><Icon name="list" size={16} color="#1657C4" />Why each answer is right or wrong</strong>
          {q.options.map((option, k) => {
            const right = k === result.correct_index;
            const mine = k === picked;
            return (
              <div key={k} style={{ display: "flex", gap: 10, alignItems: "flex-start", padding: "10px 12px", borderRadius: 10, background: right ? "#E3F4F1" : mine ? "#FCEBED" : "#FFFFFF", border: `1px solid ${right ? "#9FD3CB" : mine ? "#E9A6AF" : "#E6EBF2"}`, animation: `rise .3s ${k * 0.06}s both` }}>
                <Icon name={right ? "check" : "alert"} size={18} color={right ? "#0F766E" : mine ? "#C2283A" : "#8493A6"} style={{ marginTop: 1 }} />
                <span style={{ fontSize: 14, lineHeight: 1.5 }}>
                  <strong>{option}</strong>{mine && !right ? " (your answer)" : ""}: {reasons[k]}
                </span>
              </div>
            );
          })}
        </div>
      )}

      {result.twist && (
        <div style={{ display: "flex", gap: 10, padding: "12px 14px", borderRadius: 12, background: "#0B1F33", color: "#FFFFFF", animation: "gs-zoom .45s .2s both" }}>
          <Icon name="spark" size={20} color="#FACC15" style={{ marginTop: 1 }} />
          <span style={{ fontSize: 14, lineHeight: 1.5 }}><strong style={{ color: "#FACC15" }}>Did you know?</strong> {result.twist}</span>
        </div>
      )}

      <span style={{ fontSize: 12, color: "#4B5B6E", display: "flex", alignItems: "center", gap: 6 }}>
        <Icon name={result.source === "ai" ? "spark" : "check"} size={14} color="#4B5B6E" />
        {result.source === "ai"
          ? "Written by AI from the platform's reviewed facts. General information, not medical advice."
          : "From the platform's reviewed question bank."}
      </span>
    </div>
  );
}

function Review({ answers, bestStreak, streakDays }: { answers: Answer[]; bestStreak: number; streakDays?: number }) {
  const right = answers.filter((a) => a.result.correct).length;
  return (
    <div style={{ width: "100%", maxWidth: 640, display: "flex", flexDirection: "column", gap: 14, textAlign: "left" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 10 }}>
        <Stat icon="check" label="Correct" value={`${right}/${answers.length}`} />
        <Stat icon="flame" label="Best combo" value={`${bestStreak} in a row`} />
        {streakDays != null && <Stat icon="spark" label="Daily streak" value={`${streakDays} day${streakDays === 1 ? "" : "s"}`} />}
      </div>
      {answers.map((a, k) => (
        <details key={a.id} style={{ borderRadius: 12, background: "#112A45", border: "1px solid #2A4563", padding: "10px 14px", animation: `rise .35s ${k * 0.05}s both` }}>
          <summary style={{ cursor: "pointer", display: "flex", gap: 10, alignItems: "center", fontSize: 15, listStyle: "none" }}>
            <Icon name={a.result.correct ? "check" : "alert"} size={18} color={a.result.correct ? "#3FC4B4" : "#FF8A96"} />
            <span style={{ flex: 1 }}>{a.prompt}</span>
            <span style={{ fontSize: 13, color: a.points > 0 ? "#9FF0D0" : "#B8C7D9", whiteSpace: "nowrap" }}>{a.points > 0 ? `+${a.points}` : a.points}</span>
          </summary>
          <p style={{ margin: "8px 0 0 28px", fontSize: 14, lineHeight: 1.5, color: "#B8C7D9" }}>
            Answer: <strong style={{ color: "#FFFFFF" }}>{a.options[a.result.correct_index]}</strong>. {a.result.explanation}
          </p>
        </details>
      ))}
    </div>
  );
}

function Stat({ icon, label, value }: { icon: IconName; label: string; value: ReactNode }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 10, padding: "10px 14px", borderRadius: 12, background: "#112A45", border: "1px solid #2A4563" }}>
      <Icon name={icon} size={20} color="#8DB8FF" />
      <span style={{ display: "flex", flexDirection: "column" }}>
        <span style={{ fontSize: 12, color: "#B8C7D9" }}>{label}</span>
        <strong style={{ fontSize: 16 }}>{value}</strong>
      </span>
    </span>
  );
}

const card: CSSProperties = {
  display: "flex", flexDirection: "column", padding: 28, borderRadius: 16, background: "#FFFFFF",
  border: "1px solid #DCE3EC", boxShadow: "0 1px 2px rgba(11,31,51,0.05), 0 16px 40px rgba(11,31,51,0.08)",
};
const pill: CSSProperties = {
  display: "inline-flex", alignItems: "center", gap: 6, padding: "6px 12px", borderRadius: 999,
  background: "#FFFFFF", border: "1px solid #DCE3EC", fontSize: 13, fontWeight: 600, color: "#0B1F33",
};
const betButton: CSSProperties = {
  minHeight: 44, padding: "0 16px", borderRadius: 10, font: "inherit", fontWeight: 700, cursor: "pointer",
};
