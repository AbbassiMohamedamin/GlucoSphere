import { useEffect, useMemo, useRef, useState, type CSSProperties, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import PocketPet, { Glu, type Mood } from "@/components/PocketPet";
import { streamChat, type ChatTurn } from "@/api/chat";
import { useChatStatus } from "@/api/hooks";

/**
 * "Glu", the platform guide: what this page is for, a highlighted walkthrough,
 * and questions about using the site. It never sees health data; health
 * questions are sent to the Assistant page.
 */

interface Step {
  /** CSS selector of the element to highlight; omitted = centred card. */
  target?: string;
  title: string;
  text: string;
}

interface PageGuide {
  name: string;
  intro: string;
  steps: Step[];
}

const NAV = (to: string) => `nav[aria-label="Main"] a[href="${to}"]`;

const GUIDES: Record<string, PageGuide> = {
  "/dashboard": {
    name: "Dashboard",
    intro: "Your home page. It shows your risk score, your glucose today and what to do next.",
    steps: [
      { title: "Welcome to GlucoSphere", text: "I am Glu. I will show you around in five quick steps. You can open me again by tapping Glu and choosing Ask Glu." },
      { target: "[data-tour='risk']", title: "Your risk score", text: "A screening score from your answers. It is not a diagnosis. Each answer you give updates it." },
      { target: "[data-tour='next']", title: "What to do next", text: "Start here. These links take you to the most useful next step." },
      { target: NAV("/profile-bot"), title: "Profile bot", text: "Answer short questions here. The more you answer, the more accurate your score." },
      { target: NAV("/assistant"), title: "Assistant", text: "Ask questions about diabetes, or check a photo of the back of your eye." },
    ],
  },
  "/profile-bot": {
    name: "Profile bot",
    intro: "Answer one question at a time. Your score updates after every answer.",
    steps: [
      { target: "[role='group'][aria-label='Answers'], #bot-answer", title: "Pick an answer", text: "Choose one option, or type a number and press Answer." },
      { target: "aside", title: "Your saved answers", text: "Everything you answered appears here. Click one to change it." },
    ],
  },
  "/assistant": {
    name: "Assistant",
    intro: "Ask anything about living with diabetes, or check an eye photo.",
    steps: [
      { target: "#as-q", title: "Ask a question", text: "Type in any language and press Send. Answers are general information, not medical advice." },
      { target: "button[aria-label^='Check a photo']", title: "Check an eye photo", text: "Choose a photo of the back of the eye (a retinal photo from an eye clinic). You get a grade and a heat map of what the model looked at." },
      { target: "[data-tour='profile-toggle']", title: "Use your profile", text: "Tick this to let the assistant read your answers and scores for more personal replies. It is off unless you turn it on." },
    ],
  },
  "/explain": {
    name: "Why my score",
    intro: "See what raises and lowers your risk score, try changes in the simulator, and read how the model works.",
    steps: [
      { target: "[data-tour='drivers']", title: "What moves your score", text: "Red bars push your score up, green bars pull it down. Longer bars matter more." },
      { target: "[data-tour='suggestions']", title: "What could help", text: "Each change was tested on the real model with your other answers kept the same." },
      { target: "[data-tour='simulator']", title: "Try it yourself", text: "Move a slider to see how the model's score would change. Nothing is saved." },
      { target: "[data-tour='model']", title: "How the model works", text: "What the model learned from, how accurate it is, and its limits." },
    ],
  },
  "/report": {
    name: "My report",
    intro: "Add your latest lab results. An HbA1c result unlocks your clinical score.",
    steps: [
      { target: "[aria-label='How to add your report']", title: "PDF or form", text: "Upload your report as a PDF to keep it, or fill in the form so the platform can use the numbers." },
      { target: "aside", title: "Your clinical score", text: "Once you save an HbA1c value, your clinical score appears here." },
    ],
  },
  "/news": { name: "News", intro: "Short articles from the platform team.", steps: [
    { target: "[aria-label='Filter by category']", title: "Pick a topic", text: "Filter articles by category, then open one to read it." }] },
  "/forums": { name: "Forums", intro: "Talk with other members. Share experience, not medical advice.", steps: [
    { target: "main button.btn", title: "Start a topic", text: "Ask the community a question. You can add a photo." },
    { target: "aside", title: "Categories", text: "Browse topics by category." }] },
  "/learn": { name: "Learn", intro: "A short quiz with an explanation after every answer. Play daily to keep a streak.", steps: [] },
  "/game": { name: "Game", intro: "Bloodstream Run: steer with the arrow keys or your pointer, collect healthy items, avoid the sugar gang.", steps: [] },
  "/admin": { name: "Admin", intro: "Manage questions, the quiz, news, forum topics and users.", steps: [
    { target: "nav[aria-label='Content types']", title: "Tabs", text: "Each tab uses the same list on the left and form on the right." }] },
};

const STORAGE = "gs.guide.seen";

function seen(path: string): boolean {
  try {
    return (localStorage.getItem(STORAGE) ?? "").split(",").includes(path);
  } catch {
    return true;
  }
}

function markSeen(path: string) {
  try {
    const list = new Set((localStorage.getItem(STORAGE) ?? "").split(",").filter(Boolean));
    list.add(path);
    localStorage.setItem(STORAGE, [...list].join(","));
  } catch {
    /* private mode: the tour simply shows again */
  }
}

export function GuideAvatar({ size = 56 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 56 56" aria-hidden="true" style={{ flexShrink: 0 }}>
      <circle cx="28" cy="28" r="28" fill="#E8F0FC" />
      <g transform="translate(24 32)">
        <g className="gs-beat">
          <path d="M0 -22C0 -22 -13 -5 -13 5a13 13 0 0 0 26 0C13 -5 0 -22 0 -22z" fill="#C2283A" />
          <path d="M0 -22C0 -22 13 -5 13 5a13 13 0 0 1 -13 13z" fill="#9C1C2C" />
          <circle cx="-4" cy="4" r="2" fill="#FFFFFF" />
          <circle cx="4" cy="4" r="2" fill="#FFFFFF" />
          <path d="M-4 10c2 2 6 2 8 0" stroke="#FFFFFF" strokeWidth="1.6" fill="none" strokeLinecap="round" />
        </g>
      </g>
      <path d="M32 12h14a3 3 0 0 1 3 3v8a3 3 0 0 1 -3 3h-8l-4 4v-4h-2a3 3 0 0 1 -3 -3v-8a3 3 0 0 1 3 -3z" fill="#1657C4" />
      <path d="M36 19h.01M39 19h.01M42 19h.01" stroke="#FFFFFF" strokeWidth="2.4" strokeLinecap="round" />
    </svg>
  );
}

function Tour({ steps, onClose }: { steps: Step[]; onClose: () => void }) {
  const [index, setIndex] = useState(0);
  const [box, setBox] = useState<DOMRect | null>(null);
  const step = steps[index];

  useEffect(() => {
    const element = step.target ? document.querySelector<HTMLElement>(step.target) : null;
    if (!element) return setBox(null);
    element.scrollIntoView({ block: "center", behavior: "smooth" });
    const measure = () => setBox(element.getBoundingClientRect());
    const timer = window.setTimeout(measure, 350);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [step]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const pad = 8;
  const card: CSSProperties = box
    ? {
        position: "fixed",
        left: Math.max(16, Math.min(window.innerWidth - 356, box.left)),
        top: box.bottom + 16 + 220 < window.innerHeight ? box.bottom + 16 : Math.max(16, box.top - 236),
      }
    : { position: "fixed", left: "50%", top: "50%", transform: "translate(-50%, -50%)" };

  return (
    <div role="dialog" aria-modal="true" aria-label={step.title} style={{ position: "fixed", inset: 0, zIndex: 1000 }}>
      <div
        onClick={onClose}
        style={{
          position: "fixed",
          inset: 0,
          background: box ? "transparent" : "rgba(8,26,46,0.55)",
        }}
      />
      {box && (
        <div
          aria-hidden="true"
          className="gs-spot"
          style={{
            position: "fixed",
            left: box.left - pad,
            top: box.top - pad,
            width: box.width + pad * 2,
            height: box.height + pad * 2,
            borderRadius: 14,
            boxShadow: "0 0 0 9999px rgba(8,26,46,0.55)",
            border: "2px solid #8DB8FF",
            pointerEvents: "none",
            transition: "all .35s ease",
          }}
        />
      )}
      <div
        style={{
          ...card,
          width: 340,
          display: "flex",
          flexDirection: "column",
          gap: 10,
          padding: 20,
          borderRadius: 16,
          background: "#FFFFFF",
          color: "#0B1F33",
          boxShadow: "0 24px 64px rgba(11,31,51,0.35)",
          animation: "gs-pop .35s cubic-bezier(.2,.8,.2,1) both",
          transition: "left .35s ease, top .35s ease",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <GuideAvatar size={40} />
          <strong style={{ fontSize: 17 }}>{step.title}</strong>
        </div>
        <p style={{ margin: 0, fontSize: 15, lineHeight: 1.55, color: "#4B5B6E" }}>{step.text}</p>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ fontSize: 13, color: "#8493A6", flex: 1 }}>
            {index + 1} of {steps.length}
          </span>
          {index > 0 && (
            <button type="button" className="btn" onClick={() => setIndex(index - 1)} style={ghost}>
              Back
            </button>
          )}
          <button
            type="button"
            className="btn"
            autoFocus
            onClick={() => (index === steps.length - 1 ? onClose() : setIndex(index + 1))}
            style={primary}
          >
            {index === steps.length - 1 ? "Done" : "Next"}
          </button>
        </div>
      </div>
    </div>
  );
}

const primary: CSSProperties = {
  minHeight: 40, padding: "0 16px", borderRadius: 10, border: "none", background: "#1657C4",
  color: "#FFFFFF", font: "inherit", fontSize: 14, fontWeight: 700, cursor: "pointer",
};
const ghost: CSSProperties = {
  ...primary, background: "#FFFFFF", color: "#0B1F33", border: "1px solid #B6C2D1",
};

const generalGuide: PageGuide = {
  name: "GlucoSphere",
  intro: "Ask me about signing in, finding a feature, or getting started.",
  steps: [],
};

function helpText(question: string, guide: PageGuide) {
  if (/eye|retina|photo|image/i.test(question)) return "Open Assistant after signing in. Choose Image, then select your retinal photo.";
  if (/clinical|unlock|lab|hba1c/i.test(question)) return "Open My report and add your latest lab results. An HbA1c value unlocks the clinical score.";
  if (/first|start|sign|account|login|log in|register/i.test(question)) return "Choose Create an account, or Sign in with your existing account. On the dashboard, open Profile bot to start answering questions.";
  const topic = Object.values(GUIDES).find(item => question.toLowerCase().includes(item.name.toLowerCase()));
  if (topic) return topic.intro;
  if (/this page|here/i.test(question)) return guide.intro;
  return "I can help with signing in, the dashboard, eye photos, and lab reports. Which feature are you looking for?";
}

export function Guide({ signedIn }: { signedIn: boolean }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { data: status } = useChatStatus(signedIn);
  const base = "/" + (pathname.split("/")[1] ?? "");
  const guide = (signedIn && GUIDES[base]) || generalGuide;
  const [open, setOpen] = useState(false);
  const [touring, setTouring] = useState(false);
  const [chat, setChat] = useState<ChatTurn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [happy, setHappy] = useState(false);
  const mood: Mood = busy ? "thinking" : happy ? "happy" : "waiting";
  useEffect(() => {
    if (!happy) return;
    const timer = setTimeout(() => setHappy(false), 2300);
    return () => clearTimeout(timer);
  }, [happy]);
  const endRef = useRef<HTMLDivElement>(null);

  // First visit to a page with steps: offer the walkthrough automatically.
  useEffect(() => {
    setOpen(false);
    setTouring(false);
    if (guide?.steps.length && !seen(base)) {
      const timer = window.setTimeout(() => setTouring(true), 700);
      return () => window.clearTimeout(timer);
    }
  }, [base, guide]);

  useEffect(() => endRef.current?.scrollIntoView({ block: "nearest" }), [chat]);

  const suggestions = useMemo(
    () => ["What should I do first?", "How do I check an eye photo?", "How do I unlock the clinical score?"],
    [],
  );



  async function ask(question: string) {
    const text = question.trim();
    if (!text || busy) return;
    const history: ChatTurn[] = [...chat, { role: "user", content: text }];
    setChat([...history, { role: "assistant", content: "" }]);
    setDraft("");
    setHappy(false);
    setBusy(true);
    try {
      if (!signedIn) {
        setChat([...history, { role: "assistant", content: helpText(text, guide) }]);
        setHappy(true);
        return;
      }
      await streamChat(history, {
        mode: "guide",
        page: guide.name,
        onText: (piece) =>
          setChat((current) => {
            const next = [...current];
            next[next.length - 1] = {
              role: "assistant",
              content: next[next.length - 1].content + piece,
            };
            return next;
          }),
        onReplace: (whole) =>
          setChat((current) => [...current.slice(0, -1), { role: "assistant", content: whole }]),
      });
      setHappy(true);
    } catch {
      setChat((current) => [
        ...current.slice(0, -1),
        { role: "assistant", content: "The live guide is unavailable. " + helpText(text, guide) },
      ]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {touring && (
        <Tour
          steps={guide.steps}
          onClose={() => {
            markSeen(base);
            setTouring(false);
          }}
        />
      )}

      {open && (
        <section
          role="dialog"
          aria-label="Glu, the platform guide"
          onKeyDown={e => { if (e.key === "Escape") { setOpen(false); document.querySelector<HTMLButtonElement>(".pet-button")?.focus(); } }}
          style={{
            position: "fixed", left: 12, bottom: 96, zIndex: 900, width: "min(380px, calc(100vw - 40px))",
            maxHeight: "min(560px, calc(100vh - 140px))", display: "flex", flexDirection: "column",
            borderRadius: 18, background: "#FFFFFF", border: "1px solid #DCE3EC",
            boxShadow: "0 24px 64px rgba(11,31,51,0.28)", overflow: "hidden",
            animation: "gs-pop .3s cubic-bezier(.2,.8,.2,1) both",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "16px 18px", background: "#0B1F33", color: "#FFFFFF" }}>
            <span style={{ width: 44, flexShrink: 0 }}><Glu mood={mood} /></span>
            <div style={{ display: "flex", flexDirection: "column" }}>
              <strong style={{ fontSize: 16 }}>Hi, I am Glu</strong>
              <span style={{ fontSize: 13, color: "#B8C7D9" }}>Your guide to GlucoSphere</span>
            </div>
            <button
              type="button"
              aria-label="Close the guide"
              onClick={() => setOpen(false)}
              style={{ marginLeft: "auto", background: "none", border: "none", color: "#FFFFFF", fontSize: 22, cursor: "pointer", minWidth: 44, minHeight: 44 }}
            >
              ×
            </button>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: 18, display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ padding: 14, borderRadius: 12, background: "#F5F7FA" }}>
              <span style={{ fontSize: 13, fontWeight: 700, color: "#1657C4" }}>On this page: {guide.name}</span>
              <p style={{ margin: "6px 0 0", fontSize: 15, lineHeight: 1.5 }}>{guide.intro}</p>
              {guide.steps.length > 0 && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setOpen(false);
                    setTouring(true);
                  }}
                  style={{ ...primary, marginTop: 10 }}
                >
                  Show me around
                </button>
              )}
            </div>

            {chat.map((turn, index) => (
              <div
                key={index}
                style={{
                  alignSelf: turn.role === "user" ? "flex-end" : "flex-start",
                  maxWidth: "88%", padding: "10px 14px", fontSize: 15, lineHeight: 1.5,
                  whiteSpace: "pre-line", animation: "rise .3s both",
                  borderRadius: turn.role === "user" ? "14px 4px 14px 14px" : "4px 14px 14px 14px",
                  background: turn.role === "user" ? "#1657C4" : "#F5F7FA",
                  color: turn.role === "user" ? "#FFFFFF" : "#0B1F33",
                  border: turn.role === "user" ? "none" : "1px solid #DCE3EC",
                }}
              >
                {turn.content || (
                  <span aria-label="Thinking" style={{ display: "inline-flex", gap: 4 }}>
                    <span className="gs-dot" />
                    <span className="gs-dot" style={{ animationDelay: ".15s" }} />
                    <span className="gs-dot" style={{ animationDelay: ".3s" }} />
                  </span>
                )}
              </div>
            ))}

            {chat.length === 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {suggestions.map((s) => (
                  <button key={s} type="button" className="opt" onClick={() => ask(s)} style={suggestion}>
                    {s}
                  </button>
                ))}
                <button type="button" className="opt" onClick={() => navigate("/assistant")} style={suggestion}>
                  I have a health question →
                </button>
              </div>
            )}
            <div ref={endRef} />
          </div>

          <form
            onSubmit={(event: FormEvent) => {
              event.preventDefault();
              void ask(draft);
            }}
            style={{ display: "flex", gap: 8, padding: 12, borderTop: "1px solid #E6EBF2" }}
          >
            <label htmlFor="guide-q" className="sr-only">Ask Glu how to use the site</label>
            <input
              autoFocus
              id="guide-q"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="How do I…?"
              style={{ flex: 1, minHeight: 44, padding: "0 12px", borderRadius: 10, border: "1px solid #8493A6", font: "inherit", fontSize: 15 }}
            />
            <button type="submit" className="btn" disabled={busy || !draft.trim()} style={primary}>
              Ask
            </button>
          </form>
          {status && !status.llm && (
            <p style={{ margin: 0, padding: "0 14px 10px", fontSize: 12, color: "#8493A6" }}>
              Answers come from the built-in help text.
            </p>
          )}
        </section>
      )}

      <PocketPet mood={mood} guideOpen={open} onAsk={() => setOpen(true)} />
    </>
  );
}

const suggestion: CSSProperties = {
  minHeight: 44, padding: "8px 12px", borderRadius: 10, background: "#FFFFFF", color: "#0B1F33",
  border: "1px solid #B6C2D1", font: "inherit", fontSize: 14, fontWeight: 600, textAlign: "left",
  cursor: "pointer",
};
