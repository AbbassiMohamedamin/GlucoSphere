import { useEffect, useRef, useState, type CSSProperties } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "@/app/auth";
import {
  useAnswerQuestion,
  useCompleteness,
  useFacts,
  useNextQuestions,
  useQuestion,
} from "@/api/hooks";
import type { Question } from "@/api/types";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { FEATURE_NAMES } from "@/lib/plain";
import { ProfileBotCss } from "@/template/css";
import { ProfileBotView } from "@/template/ProfileBot.view";

interface Turn {
  key: string;
  q: string;
  a: string;
  note?: string;
}

export default function ProfileBot() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const next = useNextQuestions(1);
  const { data: facts } = useFacts();
  const { data: completeness } = useCompleteness();
  const answer = useAnswerQuestion();

  const [editing, setEditing] = useState<string | null>(null);
  const edited = useQuestion(editing);
  const [thread, setThread] = useState<Turn[]>([]);
  const before = useRef<number | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const current: Question | undefined = editing ? edited.data : next.data?.questions[0];

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [thread.length, current?.code]);

  function submit(value: unknown, label: string) {
    if (!current || answer.isPending) return;
    const question = current;
    answer.mutate(
      { code: question.code, value },
      {
        onSuccess: (response) => {
          const risk = response.assessment.lifestyle;
          let note: string | undefined;
          if (risk) {
            const now = risk.probability;
            const was = before.current;
            note =
              was == null
                ? `Saved. Your risk score is now ${(now * 100).toFixed(0)}%.`
                : Math.abs(now - was) < 0.0005
                  ? "Saved. That did not change your score."
                  : `Saved. Your score ${now > was ? "went up" : "went down"} to ${(now * 100).toFixed(0)}%.`;
            before.current = now;
          }
          setThread((t) => [...t, { key: `${question.code}-${t.length}`, q: question.text, a: label, note }]);
          setEditing(null);
        },
        onError: (error) => {
          setThread((t) => [
            ...t,
            { key: `${question.code}-e${t.length}`, q: question.text, a: label, note: `Not saved: ${error.message}` },
          ]);
        },
      },
    );
  }

  const isChoice = current?.answer_type === "single";
  const loading = next.isLoading || (editing != null && edited.isLoading);
  const done = !loading && !current;

  const v = {
    header: <TopBar />,
    firstName: user?.first_name ?? "there",
    thread: thread.map((t) => ({ ...t, key: t.key })),
    hasCurrent: Boolean(current),
    current: current
      ? {
          text: current.text,
          isNew: editing != null || current.is_new,
          badge: editing ? "Change your answer" : "New question",
          isChoice,
          options: isChoice
            ? current.options.map((label) => ({ key: label, label, pick: () => submit(label, label) }))
            : [],
        }
      : { options: [] },
    numberInput: current ? (
      <>
        {current.help_text && <p style={{ margin: 0, fontSize: 14, color: "#4B5B6E" }}>{current.help_text}</p>}
        {!isChoice && <FreeAnswer key={current.code} question={current} busy={answer.isPending} onSubmit={submit} />}
        {editing && (
          <button type="button" onClick={() => setEditing(null)} style={linkButton}>Cancel</button>
        )}
        {answer.isPending && <p role="status" style={{ margin: 0, fontSize: 14, color: "#4B5B6E" }}>Saving and updating your score…</p>}
        <div ref={endRef} />
      </>
    ) : loading ? (
      <p role="status" style={{ margin: 0, color: "#4B5B6E" }}>Finding your next question…</p>
    ) : null,
    done,
    reset: () => navigate("/dashboard"),
    progress: `${Math.round((completeness?.weighted ?? 0) * 100)}%`,
    progressLabel: completeness ? `${completeness.answered_count} of ${completeness.total_count}` : "",
    empty: (facts?.length ?? 0) === 0,
    facts: (facts ?? []).map((f) => ({
      key: f.code,
      topic: FEATURE_NAMES[f.code] ?? f.topic,
      a: f.unit && !f.answer.endsWith(f.unit) ? `${f.answer} ${f.unit}` : f.answer,
      hint: f.stale ? "Out of date. Click to update" : "Click to change",
      edit: () => {
        setEditing(f.code);
        window.scrollTo({ top: 0, behavior: "smooth" });
      },
    })),
  };

  return (
    <>
      <PageStyle css={ProfileBotCss} />
      <ProfileBotView v={v} />
    </>
  );
}

/** Number, text and multi-choice answers. BMI gets a height and weight helper. */
function FreeAnswer({
  question,
  busy,
  onSubmit,
}: {
  question: Question;
  busy: boolean;
  onSubmit: (value: unknown, label: string) => void;
}) {
  const [draft, setDraft] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [height, setHeight] = useState("");
  const [weight, setWeight] = useState("");

  if (question.answer_type === "multi") {
    return (
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(picked, picked.join(", ") || "None");
        }}
        style={{ display: "flex", flexDirection: "column", gap: 10 }}
      >
        <div role="group" aria-label="Answers" style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          {question.options.map((option) => {
            const on = picked.includes(option);
            return (
              <button
                key={option} type="button" className="opt" aria-pressed={on}
                onClick={() => setPicked(on ? picked.filter((p) => p !== option) : [...picked, option])}
                style={{ ...optionStyle, ...(on ? { background: "#1657C4", color: "#FFFFFF", borderColor: "#1657C4" } : {}) }}
              >
                {option}
              </button>
            );
          })}
        </div>
        <button type="submit" className="btn" disabled={busy} style={{ ...primary, alignSelf: "flex-start" }}>Answer</button>
      </form>
    );
  }

  const isNumber = question.answer_type === "number";
  const number = Number(draft);
  const inRange =
    !isNumber ||
    (draft !== "" && !Number.isNaN(number) &&
      (question.minimum == null || number >= question.minimum) &&
      (question.maximum == null || number <= question.maximum));
  const bmi = Number(weight) / (Number(height) / 100) ** 2;
  const bmiOk = Number.isFinite(bmi) && bmi >= 12 && bmi <= 80;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!draft.trim() || !inRange) return;
          onSubmit(isNumber ? number : draft.trim(), question.unit ? `${draft} ${question.unit}` : draft);
        }}
        style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}
      >
        <label htmlFor="bot-answer" className="sr-only" style={srOnly}>Your answer</label>
        <input
          id="bot-answer"
          type={isNumber ? "number" : "text"}
          inputMode={isNumber ? "decimal" : undefined}
          step="any"
          min={question.minimum ?? undefined}
          max={question.maximum ?? undefined}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={isNumber ? (question.minimum != null ? `${question.minimum} to ${question.maximum}` : "Number") : "Type your answer"}
          style={field}
        />
        {question.unit && <span style={{ fontSize: 15, color: "#4B5B6E" }}>{question.unit}</span>}
        <button type="submit" className="btn" disabled={busy || !draft.trim() || !inRange} style={primary}>Answer</button>
      </form>
      {isNumber && draft !== "" && !inRange && (
        <p role="alert" style={{ margin: 0, fontSize: 14, color: "#8E1626" }}>
          Please enter a value between {question.minimum} and {question.maximum}.
        </p>
      )}
      {question.code === "bmi" && (
        <details style={{ fontSize: 14, color: "#4B5B6E" }}>
          <summary style={{ cursor: "pointer", fontWeight: 600, color: "#1657C4", minHeight: 32 }}>Don't know your BMI? Work it out</summary>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10, marginTop: 10 }}>
            <input aria-label="Height in cm" type="number" placeholder="Height (cm)" value={height} onChange={(e) => setHeight(e.target.value)} style={{ ...field, width: 140 }} />
            <input aria-label="Weight in kg" type="number" placeholder="Weight (kg)" value={weight} onChange={(e) => setWeight(e.target.value)} style={{ ...field, width: 140 }} />
            <button type="button" className="sm" disabled={!bmiOk} onClick={() => setDraft(bmi.toFixed(1))} style={{ ...optionStyle, minHeight: 44 }}>
              {bmiOk ? `Use ${bmi.toFixed(1)}` : "Use"}
            </button>
          </div>
        </details>
      )}
    </div>
  );
}

const field: CSSProperties = {
  width: 180, minHeight: 46, padding: "0 14px", borderRadius: 10, border: "1px solid #8493A6",
  background: "#FFFFFF", color: "#0B1F33", font: "inherit", fontSize: 16,
};
const primary: CSSProperties = {
  minHeight: 46, padding: "0 18px", borderRadius: 10, background: "#1657C4", color: "#FFFFFF",
  border: "none", font: "inherit", fontWeight: 600, cursor: "pointer",
};
const optionStyle: CSSProperties = {
  minHeight: 46, padding: "0 18px", borderRadius: 10, background: "#FFFFFF", color: "#0B1F33",
  border: "1px solid #8493A6", font: "inherit", fontWeight: 600, cursor: "pointer",
};
const linkButton: CSSProperties = {
  alignSelf: "flex-start", minHeight: 40, padding: 0, border: "none", background: "none",
  color: "#1657C4", font: "inherit", fontSize: 14, fontWeight: 600, cursor: "pointer", textDecoration: "underline",
};
const srOnly: CSSProperties = {
  position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)", whiteSpace: "nowrap",
};
