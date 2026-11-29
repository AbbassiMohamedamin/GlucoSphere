import { useEffect, useRef, useState } from "react";

import { streamChat, type ChatTurn } from "@/api/chat";
import { api, request } from "@/api/client";
import {
  useAssessment,
  useChatStatus,
  useFacts,
  useSuggestedPrompts,
  useUploadScan,
} from "@/api/hooks";
import type { Scan } from "@/api/types";
import { Icon } from "@/components/template/Icons";
import { PageStyle } from "@/components/template/PageStyle";
import { ScanExtra } from "@/components/template/ScanExtra";
import { TopBar } from "@/components/template/TopBar";
import { Markdownish } from "@/lib/markdown";
import { BAND_TEXT, FEATURE_NAMES, GRADE_NAMES } from "@/lib/plain";
import { AssistantCss } from "@/template/css";
import { AssistantView } from "@/template/Assistant.view";

type Msg =
  | { kind: "user"; id: string; text: string }
  | { kind: "image"; id: string; text: string; image: string; scanning: boolean }
  | { kind: "bot"; id: string; text: string; engine?: string; guard?: string; sources?: string[]; failed?: boolean }
  | { kind: "scan"; id: string; scan: Scan };

const PROFILE_KEY = "gs.assistant.useProfile";
const MAX_IMAGE = 12 * 1024 * 1024;
let counter = 0;
const nextId = () => `m${++counter}`;
const WELCOME: Msg = {
  kind: "bot",
  id: "hello",
  text: "Hello. Ask me anything about diabetes: food, activity, readings or how this platform works. " +
    "You can also press Image to check a photo of the back of your eye.",
};

interface SavedConversation {
  id: string;
  title: string;
  updated_at: string;
}

function conversationTurns(messages: Msg[]): ChatTurn[] {
  return messages.flatMap((message): ChatTurn[] => {
    if (message.kind === "user") return [{ role: "user", content: message.text }];
    if (message.kind === "bot" && message.id !== "hello" && !message.failed && message.text) {
      return [{ role: "assistant", content: message.text }];
    }
    return [];
  });
}

export default function Assistant() {
  const status = useChatStatus();
  const { data: facts } = useFacts();
  const { data: assessment } = useAssessment();
  const { data: prompts } = useSuggestedPrompts();
  const upload = useUploadScan();

  const [msgs, setMsgs] = useState<Msg[]>([WELCOME]);
  const [history, setHistory] = useState<SavedConversation[] | null>(null);
  const [saved, setSaved] = useState<{ id: string; turns: string } | null>(null);
  const [historyBusy, setHistoryBusy] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [draft, setDraft] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [useProfile, setUseProfile] = useState(() => {
    try {
      return localStorage.getItem(PROFILE_KEY) === "1";
    } catch {
      return false;
    }
  });
  const fileRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const lastScan = [...msgs].reverse().find((m): m is Extract<Msg, { kind: "scan" }> => m.kind === "scan");
  const turns = conversationTurns(msgs);
  const unsaved = turns.length > 0 && JSON.stringify(turns) !== saved?.turns;
  const conversationBusy = streaming || historyBusy || upload.isPending;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [msgs]);
  useEffect(() => () => abortRef.current?.abort(), []);

  function toggleProfile(on: boolean) {
    setUseProfile(on);
    try {
      localStorage.setItem(PROFILE_KEY, on ? "1" : "0");
    } catch {
      /* private mode: the choice lasts for this visit only */
    }
  }

  async function withHistory(action: () => Promise<void>) {
    setHistoryBusy(true);
    setHistoryError("");
    try {
      await action();
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : "Could not access conversation history.");
    } finally {
      setHistoryBusy(false);
    }
  }

  function resetConversation() {
    setMsgs([WELCOME]);
    setSaved(null);
    setDraft("");
    setHistoryError("");
  }

  function openConversation(id: string) {
    if (unsaved && !window.confirm("Discard unsaved messages in this conversation?")) return;
    void withHistory(async () => {
      const item = await api.get<SavedConversation & { messages: ChatTurn[] }>(`/chat/history/${id}`);
      setMsgs([WELCOME, ...item.messages.map((turn): Msg => ({
        kind: turn.role === "user" ? "user" : "bot", text: turn.content, id: nextId(),
      }))]);
      setSaved({ id: item.id, turns: JSON.stringify(item.messages) });
      setDraft("");
      setHistory(null);
    });
  }

  function saveConversation() {
    void withHistory(async () => {
      const body = { messages: turns };
      const item = saved
        ? await request<SavedConversation>(`/chat/history/${saved.id}`, { method: "PUT", body })
        : await api.post<SavedConversation>("/chat/history", body);
      setSaved({ id: item.id, turns: JSON.stringify(turns) });
      setHistory((items) => items && [item, ...items.filter((entry) => entry.id !== item.id)]);
    });
  }

  async function ask(question: string, scanId?: string) {
    const text = question.trim();
    if (!text || conversationBusy) return;
    if (/^(?:hi|hello|hey|good (?:morning|afternoon|evening))(?:[!.,?]+)?$/i.test(text)) {
      const userId = nextId();
      const botId = nextId();
      setMsgs((all) => [
        ...all,
        { kind: "user", id: userId, text },
        { kind: "bot", id: botId, text: "Hi! How can I help you today?" },
      ]);
      setDraft("");
      return;
    }
    const recent = turns.slice(-10).map((turn) => ({ ...turn, content: turn.content.slice(0, 4000) }));
    const botId = nextId();
    setMsgs((all) => [...all, { kind: "user", id: nextId(), text }, { kind: "bot", id: botId, text: "" }]);
    setDraft("");
    setStreaming(true);
    const controller = new AbortController();
    abortRef.current = controller;
    const patch = (fn: (m: Extract<Msg, { kind: "bot" }>) => Partial<Extract<Msg, { kind: "bot" }>>) =>
      setMsgs((all) => all.map((m) => (m.id === botId && m.kind === "bot" ? { ...m, ...fn(m) } : m)));
    try {
      const done = await streamChat([...recent, { role: "user", content: text }], {
        mode: "health",
        useProfile,
        scanId: scanId ?? lastScan?.scan.id ?? null,
        page: "assistant",
        signal: controller.signal,
        onText: (chunk) => patch((m) => ({ text: m.text + chunk })),
        onReplace: (whole) => patch(() => ({ text: whole })),
      });
      patch(() => ({ engine: done.engine, guard: done.guard?.stage, sources: done.sources.map((s) => s.name) }));
    } catch (error) {
      if (controller.signal.aborted) return;
      patch((m) => ({
        failed: true,
        text: m.text || `Sorry, I could not answer just now (${error instanceof Error ? error.message : "network error"}). Please try again.`,
      }));
    } finally {
      setStreaming(false);
    }
  }

  function checkImage(file: File) {
    if (conversationBusy) return;
    if (!file.type.startsWith("image/")) {
      setMsgs((all) => [...all, { kind: "bot", id: nextId(), text: "That file is not an image. Please choose a JPG or PNG photo.", failed: true }]);
      return;
    }
    if (file.size > MAX_IMAGE) {
      setMsgs((all) => [...all, { kind: "bot", id: nextId(), text: "That photo is larger than 12 MB. Please choose a smaller one.", failed: true }]);
      return;
    }
    const imageId = nextId();
    setMsgs((all) => [...all, { kind: "image", id: imageId, text: "Please check this eye photo.", image: URL.createObjectURL(file), scanning: true }]);
    upload.mutate(
      { file },
      {
        onSuccess: (scan) =>
          setMsgs((all) => [
            ...all.map((m) => (m.id === imageId ? { ...m, scanning: false } : m)),
            { kind: "scan", id: nextId(), scan },
          ]),
        onError: (error) =>
          setMsgs((all) => [
            ...all.map((m) => (m.id === imageId ? { ...m, scanning: false } : m)),
            { kind: "bot", id: nextId(), text: `I could not check that photo: ${error.message}`, failed: true },
          ]),
      },
    );
  }

  const latest = assessment?.lifestyle;
  const known: Array<{ key: string; label: string; value: string }> = [];
  if (latest) {
    known.push({ key: "risk", label: "Risk score", value: `${Math.round(latest.probability * 100)}% (${BAND_TEXT[latest.band].label.toLowerCase()})` });
  }
  for (const f of (facts ?? []).slice(0, 5)) {
    known.push({ key: f.code, label: FEATURE_NAMES[f.code] ?? f.topic, value: f.unit && !f.answer.endsWith(f.unit) ? `${f.answer} ${f.unit}` : f.answer });
  }
  if (known.length === 0) known.push({ key: "none", label: "Nothing yet", value: "Answer a few profile questions" });

  const llm = status.data?.llm;
  const waiting = streaming && msgs.at(-1)?.kind === "bot" && !(msgs.at(-1) as { text: string }).text;

  const v = {
    header: <TopBar />,
    controls: (
      <>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12, marginTop: 6 }}>
        <span
          title={llm ? "Answers are written by an AI model (via Groq) using reviewed facts." : "Answers come from reviewed health facts. No AI model is connected."}
          style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 12px", borderRadius: 999, fontSize: 13, fontWeight: 600, background: llm ? "#E8F0FC" : "#EEF2F7", color: llm ? "#1657C4" : "#4B5B6E" }}
        >
          <span aria-hidden="true" style={{ width: 8, height: 8, borderRadius: "50%", background: llm ? "#1657C4" : "#8493A6" }} />
          {status.isLoading ? "Connecting…" : llm ? "AI answers on" : "Reviewed answers"}
        </span>
        <label data-tour="profile-toggle" style={{ display: "inline-flex", alignItems: "center", gap: 8, minHeight: 44, fontSize: 14, fontWeight: 500, cursor: "pointer" }}>
          <input type="checkbox" checked={useProfile} onChange={(e) => toggleProfile(e.target.checked)} style={{ width: 18, height: 18, accentColor: "#1657C4" }} />
          Use my profile for personal answers
        </label>
      </div>
      <div className="gs-assistant-history">
        <button type="button" disabled={conversationBusy} aria-expanded={history !== null}
          onClick={() => history !== null ? setHistory(null) : void withHistory(async () => {
            setHistory(await api.get<SavedConversation[]>("/chat/history"));
          })}>
          History
        </button>
        <button type="button" disabled={conversationBusy || !unsaved} onClick={saveConversation}>
          {saved && !unsaved ? "Saved" : "Save conversation"}
        </button>
        <button type="button" disabled={conversationBusy} onClick={() => {
          if (!unsaved || window.confirm("Discard unsaved messages in this conversation?")) resetConversation();
        }}>New chat</button>
      </div>
      {historyError && <p role="alert">{historyError}</p>}
      {history !== null && (
        <section aria-label="Private conversation history">
          <p>Saved chats are private. Open a chat to continue it with its previous messages.</p>
          {history.length === 0 ? <p>No saved conversations yet.</p> : (
            <ul className="gs-assistant-history-list">
              {history.map((item) => (
                <li key={item.id}>
                  <button type="button" disabled={conversationBusy} onClick={() => openConversation(item.id)}>
                    {item.title}
                  </button>
                  <button type="button" disabled={conversationBusy} aria-label={`Delete ${item.title}`}
                    onClick={() => {
                      if (!window.confirm("Delete this saved conversation?")) return;
                      void withHistory(async () => {
                        await api.delete(`/chat/history/${item.id}`);
                        setHistory((items) => items?.filter((entry) => entry.id !== item.id) ?? null);
                        if (saved?.id === item.id) resetConversation();
                      });
                    }}>Delete</button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      </>
    ),
    msgs: msgs.map((m) => {
      if (m.kind === "user") return { key: m.id, isUser: true, text: m.text };
      if (m.kind === "image") {
        return {
          key: m.id, isImage: true, text: m.scanning ? "Checking this photo…" : m.text,
          image: m.image,
        };
      }
      if (m.kind === "bot") {
        if (!m.text) return { key: m.id };
        return {
          key: m.id, isBot: true, text: <Markdownish text={m.text} />,
          after: m.engine ? <Provenance engine={m.engine} guard={m.guard} sources={m.sources ?? []} /> : null,
        };
      }
      const scan = m.scan;
      const clear = scan.severity === 0;
      return {
        key: m.id,
        detected: !clear,
        clear,
        title: GRADE_NAMES[scan.predicted_class] ?? scan.predicted_class,
        confidence: `${Math.round(scan.confidence * 100)}%`,
        scanExtra: <ScanExtra scan={scan} onExplain={() => ask("Explain my eye photo result in simple words. What should I do next?", scan.id)} busy={streaming} />,
      };
    }),
    typing: (
      <>
        {msgs.some((m) => m.kind === "image" && m.scanning) && <Scanning />}
        {waiting && (
          <div role="status" aria-label="The assistant is writing" style={{ alignSelf: "flex-start", display: "inline-flex", gap: 5, padding: "14px 16px", borderRadius: "4px 14px 14px 14px", background: "#F5F7FA", border: "1px solid #DCE3EC" }}>
            <span className="gs-dot" />
            <span className="gs-dot" style={{ animationDelay: ".15s" }} />
            <span className="gs-dot" style={{ animationDelay: ".3s" }} />
          </div>
        )}
        <div ref={endRef} />
      </>
    ),
    fileInput: (
      <input
        ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) checkImage(file);
          e.target.value = "";
        }}
      />
    ),
    send: (e: React.FormEvent) => {
      e.preventDefault();
      void ask(draft);
    },
    pickImage: () => fileRef.current?.click(),
    busy: conversationBusy,
    draft,
    setDraft: (e: React.ChangeEvent<HTMLInputElement>) => setDraft(e.target.value),
    cantSend: conversationBusy || !draft.trim(),
    known,
    prompts: (prompts ?? []).slice(0, 4).map((text) => ({ key: text, text, ask: () => void ask(text) })),
  };

  return (
    <>
      <PageStyle css={AssistantCss} />
      <AssistantView v={v} />
    </>
  );
}

function Provenance({ engine, guard, sources }: { engine: string; guard?: string; sources: string[] }) {
  if (engine === "guard") {
    return (
      <span style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 8, fontSize: 12, fontWeight: 700, color: "#0F766E", whiteSpace: "normal" }}>
        <Icon name="shield" size={14} color="#0F766E" />
        {guard === "output" ? "Safety filter: the AI's answer was replaced" : "Safety filter: outside the assistant's topics"}
      </span>
    );
  }
  return (
    <span style={{ display: "block", marginTop: 8, fontSize: 12, color: "#4B5B6E", whiteSpace: "normal" }}>
      {engine === "ai" ? "Written by AI" : "From reviewed health facts"}
      {sources.length > 0 && ` · based on ${sources.slice(0, 3).join(", ")}`}
    </span>
  );
}

function Scanning() {
  return (
    <div role="status" style={{ alignSelf: "flex-start", display: "flex", alignItems: "center", gap: 12, padding: "12px 16px", borderRadius: "4px 14px 14px 14px", background: "#0B1F33", color: "#FFFFFF", fontSize: 15 }}>
      <span aria-hidden="true" style={{ position: "relative", width: 44, height: 44, borderRadius: "50%", background: "radial-gradient(circle at 45% 45%, #E86A3A, #8E2A12 70%, #2A0E06)", overflow: "hidden", flexShrink: 0 }}>
        <span className="gs-scanline" />
      </span>
      Looking at the blood vessels in your photo…
    </div>
  );
}
