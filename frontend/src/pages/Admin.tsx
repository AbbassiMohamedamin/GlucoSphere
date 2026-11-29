import { useState, type CSSProperties, type FormEvent, type ReactNode } from "react";

import { useAuth } from "@/app/auth";
import { api } from "@/api/client";
import {
  useAdminMutation,
  useAdminQuiz,
  useAdminUsers,
  useBankQuestions,
  useDeleteBankQuestion,
  useNews,
  usePatients,
  useSaveBankQuestion,
  useSetRole,
  useTopics,
} from "@/api/hooks";
import type { AdminQuiz, BankQuestion, NewsArticle } from "@/api/types";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { BAND_TEXT, GRADE_NAMES, ago } from "@/lib/plain";
import { AdminCss } from "@/template/css";
import { AdminView } from "@/template/Admin.view";

type Tab = "questions" | "quiz" | "news" | "topics" | "users" | "patients";

const TAB_NAMES: Record<Tab, string> = {
  questions: "Profile questions", quiz: "Quiz", news: "News", topics: "Forum topics", users: "Users", patients: "Patients",
};
const INTRO: Record<Tab, string> = {
  questions: "Questions the profile bot asks. Questions that feed the risk model keep their answer values; new ones are for profiling only.",
  quiz: "Questions for the daily education quiz.",
  news: "Articles shown on the News page and the dashboard.",
  topics: "Remove forum topics that break the community rules.",
  users: "Change what each account can do.",
  patients: "Patients assigned to you, with their latest screening scores.",
};

const CHIP_ON = { chipBg: "#FCEBED", chipBorder: "#E9A6AF", chipFg: "#8E1626" };
const CHIP_OFF = { chipBg: "#EEF2F7", chipBorder: "#DCE3EC", chipFg: "#4B5B6E" };
const CHIP_BLUE = { chipBg: "#E8F0FC", chipBorder: "#B4C9EE", chipFg: "#1657C4" };
const CHIP_GOOD = { chipBg: "#E3F4F1", chipBorder: "#9FD3CB", chipFg: "#0F766E" };

interface Row {
  key: string;
  text: ReactNode;
  alert: string;
  chipBg: string;
  chipBorder: string;
  chipFg: string;
  answered: string;
  bg: string;
  canEdit: boolean;
  edit?: () => void;
  remove: () => void;
  removeLabel: string;
}

export default function Admin() {
  const { hasRole } = useAuth();
  const isAdmin = hasRole("admin");
  const tabs: Tab[] = isAdmin ? ["questions", "quiz", "news", "topics", "users", "patients"] : ["patients"];
  const [tab, setTab] = useState<Tab>(tabs[0]);

  // Question form, laid out exactly as in the template.
  const bank = useBankQuestions();
  const saveQuestion = useSaveBankQuestion();
  const removeQuestion = useDeleteBankQuestion();
  const [editing, setEditing] = useState<BankQuestion | null>(null);
  const [draft, setDraft] = useState("");
  const [answerType, setAnswerType] = useState("single");
  const [opts, setOpts] = useState("Yes, No, Not sure");
  const [notify, setNotify] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const quiz = useAdminQuiz();
  const quizOps = useAdminMutation("quiz");
  const news = useNews();
  const newsOps = useAdminMutation("news");
  const topics = useTopics();
  const topicOps = useAdminMutation("topics");
  const users = useAdminUsers();
  const setRole = useSetRole();
  const patients = usePatients();

  const [editQuiz, setEditQuiz] = useState<AdminQuiz | "new">("new");
  const [editNews, setEditNews] = useState<NewsArticle | "new">("new");
  const [picked, setPicked] = useState<string | null>(null);

  function resetQuestion() {
    setEditing(null);
    setDraft("");
    setAnswerType("single");
    setOpts("Yes, No, Not sure");
    setNotify(true);
    setError(null);
  }

  function confirmThen(message: string, action: () => void) {
    if (window.confirm(message)) action();
  }

  let rows: Row[] = [];
  let cols = { a: "Question", b: "Alert", c: "Answered" };
  let count = 0;

  if (tab === "questions") {
    const list = bank.data ?? [];
    count = list.filter((q) => q.is_active).length;
    rows = list.map((q) => ({
      key: q.id,
      text: q.is_active ? q.text : <span style={{ color: "#8493A6" }}>{q.text} (inactive)</span>,
      alert: q.alert_on_publish ? "Popup on" : "Off",
      ...(q.alert_on_publish ? CHIP_ON : CHIP_OFF),
      answered: `${q.answered_count} answered`,
      bg: editing?.id === q.id ? "#F5F9FF" : "#FFFFFF",
      canEdit: true,
      edit: () => {
        setEditing(q);
        setDraft(q.text);
        setAnswerType(q.answer_type);
        setOpts(q.options.map((o) => o.label).join(", "));
        setNotify(q.alert_on_publish);
        setError(null);
      },
      remove: q.is_active
        ? () => confirmThen(`Stop asking "${q.text}"? Past answers are kept.`, () => removeQuestion.mutate(q.id))
        : () => saveQuestion.mutate({ id: q.id, is_active: true }),
      removeLabel: q.is_active ? "Deactivate" : "Reactivate",
    }));
  } else if (tab === "quiz") {
    cols = { a: "Question", b: "Category", c: "Options" };
    const list = quiz.data ?? [];
    count = list.length;
    rows = list.map((q) => ({
      key: q.id, text: q.prompt, alert: q.category, ...CHIP_BLUE,
      answered: `${q.options.length} options`,
      bg: editQuiz !== "new" && editQuiz.id === q.id ? "#F5F9FF" : "#FFFFFF",
      canEdit: true, edit: () => setEditQuiz(q),
      remove: () => confirmThen("Delete this quiz question?", () => quizOps.remove.mutate(q.id)),
      removeLabel: "Delete",
    }));
  } else if (tab === "news") {
    cols = { a: "Title", b: "Category", c: "Published" };
    const list = news.data ?? [];
    count = list.length;
    rows = list.map((a) => ({
      key: a.id, text: a.title, alert: a.category, ...CHIP_BLUE,
      answered: new Date(a.published_at).toLocaleDateString(),
      bg: editNews !== "new" && editNews.id === a.id ? "#F5F9FF" : "#FFFFFF",
      canEdit: true,
      edit: () => {
        // The list omits the body; load the full article before editing.
        void api.get<NewsArticle>(`/news/${a.slug}`).then(setEditNews);
      },
      remove: () => confirmThen(`Delete "${a.title}"?`, () => newsOps.remove.mutate(a.id)),
      removeLabel: "Delete",
    }));
  } else if (tab === "topics") {
    cols = { a: "Topic", b: "Category", c: "Replies" };
    const list = topics.data ?? [];
    count = list.length;
    rows = list.map((t) => ({
      key: t.id, text: t.title, alert: t.category, ...CHIP_BLUE,
      answered: `${t.reply_count} replies · ${ago(t.last_activity_at ?? t.created_at)}`,
      bg: "#FFFFFF", canEdit: false,
      remove: () => confirmThen(`Remove "${t.title}" and all its replies?`, () => topicOps.remove.mutate(t.id)),
      removeLabel: "Remove",
    }));
  } else if (tab === "users") {
    cols = { a: "Account", b: "Role", c: "Joined" };
    const list = users.data?.users ?? [];
    count = users.data?.total ?? 0;
    rows = list.map((u) => ({
      key: u.id,
      text: (<><strong style={{ fontWeight: 600 }}>{u.name}</strong><br /><span style={{ fontSize: 13, color: "#4B5B6E" }}>{u.email}</span></>),
      alert: u.role, ...(u.role === "admin" ? CHIP_ON : u.role === "clinician" ? CHIP_BLUE : CHIP_OFF),
      answered: new Date(u.created_at).toLocaleDateString(),
      bg: picked === u.id ? "#F5F9FF" : "#FFFFFF",
      canEdit: false,
      remove: () => setPicked(u.id),
      removeLabel: "Change role",
    }));
  } else {
    cols = { a: "Patient", b: "Risk", c: "Profile" };
    const list = patients.data ?? [];
    count = list.length;
    rows = list.map((p) => {
      const band = p.risk_band ? BAND_TEXT[p.risk_band] : null;
      return {
        key: p.profile_id,
        text: (<><strong style={{ fontWeight: 600 }}>{p.name}</strong><br /><span style={{ fontSize: 13, color: "#4B5B6E" }}>{p.email}</span></>),
        alert: band && p.latest_probability != null ? `${band.label} · ${Math.round(p.latest_probability * 100)}%` : "No score",
        ...(p.risk_band === "high" ? CHIP_ON : p.risk_band === "low" ? CHIP_GOOD : p.risk_band ? { chipBg: "#FDF0DF", chipBorder: "#F0C48A", chipFg: "#8A3F06" } : CHIP_OFF),
        answered: `${Math.round(p.completeness * 100)}% complete`,
        bg: picked === p.profile_id ? "#F5F9FF" : "#FFFFFF",
        canEdit: false,
        remove: () => setPicked(picked === p.profile_id ? null : p.profile_id),
        removeLabel: picked === p.profile_id ? "Hide" : "Details",
      };
    });
  }

  let otherForm: ReactNode = null;
  if (tab === "quiz") {
    otherForm = <QuizForm key={editQuiz === "new" ? "new" : editQuiz.id} row={editQuiz === "new" ? null : editQuiz} ops={quizOps} onDone={() => setEditQuiz("new")} />;
  } else if (tab === "news") {
    otherForm = <NewsForm key={editNews === "new" ? "new" : editNews.id} row={editNews === "new" ? null : editNews} ops={newsOps} onDone={() => setEditNews("new")} />;
  } else if (tab === "topics") {
    otherForm = <SideNote title="Moderation">Removing a topic deletes every reply in it. Members are not notified.</SideNote>;
  } else if (tab === "users") {
    const user = users.data?.users.find((u) => u.id === picked);
    otherForm = user ? (
      <SideCard title={`Role for ${user.name}`}>
        {(["patient", "clinician", "admin"] as const).map((role) => (
          <button key={role} type="button" className="sm" aria-pressed={user.role === role}
            onClick={() => setRole.mutate({ id: user.id, role })} disabled={user.role === role || setRole.isPending}
            style={{ ...sideButton, ...(user.role === role ? { background: "#1657C4", color: "#FFFFFF", borderColor: "#1657C4" } : {}) }}>
            {role[0].toUpperCase() + role.slice(1)}
          </button>
        ))}
        {setRole.error && <p role="alert" style={errorText}>{setRole.error.message}</p>}
      </SideCard>
    ) : <SideNote title="Roles">Press Change role on an account. Clinicians see their assigned patients; admins manage content.</SideNote>;
  } else if (tab === "patients") {
    const p = patients.data?.find((x) => x.profile_id === picked);
    otherForm = p ? (
      <SideCard title={p.name}>
        <Detail label="Latest risk score" value={p.latest_probability != null ? `${Math.round(p.latest_probability * 100)}%` : "None yet"} />
        <Detail label="Profile complete" value={`${Math.round(p.completeness * 100)}%`} />
        <Detail label="Latest eye photo" value={p.latest_scan_class ? GRADE_NAMES[p.latest_scan_class] ?? p.latest_scan_class : "None"} />
        <Detail label="Last active" value={p.last_activity ? ago(p.last_activity) : "Never"} />
        <p style={{ margin: 0, fontSize: 13, color: "#4B5B6E" }}>Screening scores, not diagnoses. Uploaded reports stay private to the patient.</p>
      </SideCard>
    ) : <SideNote title="Patients">Press Details on a patient to see their latest scores.</SideNote>;
  }

  const v = {
    header: <TopBar />,
    intro: INTRO[tab],
    tabs: tabs.map((t) => ({
      key: t, name: TAB_NAMES[t], on: t === tab, cls: t === tab ? "tab on" : "tab",
      pick: () => { setTab(t); setPicked(null); },
    })),
    tabTitle: TAB_NAMES[tab],
    countLabel: `${count} ${tab === "questions" ? "active" : "in total"}`,
    cols,
    rows,
    questionTab: tab === "questions",
    otherForm,
    formTitle: editing ? "Edit question" : "New question",
    saveLabel: saveQuestion.isPending ? "Saving…" : editing ? "Save changes" : "Publish question",
    editing: Boolean(editing),
    cancel: resetQuestion,
    draft,
    setDraft: (e: React.ChangeEvent<HTMLInputElement>) => setDraft(e.target.value),
    answerType,
    setAnswerType: (e: React.ChangeEvent<HTMLSelectElement>) => setAnswerType(e.target.value),
    opts,
    setOpts: (e: React.ChangeEvent<HTMLInputElement>) => setOpts(e.target.value),
    notify,
    toggleNotify: (e: React.ChangeEvent<HTMLInputElement>) => setNotify(e.target.checked),
    save: (e: FormEvent) => {
      e.preventDefault();
      const text = draft.trim();
      if (text.length < 4) return setError("Write the question first.");
      const options = ["single", "multi"].includes(answerType)
        ? opts.split(",").map((o) => o.trim()).filter(Boolean)
        : [];
      if (["single", "multi"].includes(answerType) && options.length < 2) return setError("Add at least two answer options.");
      const body: Record<string, unknown> = { text, answer_type: answerType, options, alert_on_publish: notify };
      if (editing) body.id = editing.id;
      else {
        body.code = `custom_${text.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40)}_${Date.now().toString(36).slice(-4)}`;
        body.topic = "Profile";
      }
      setError(null);
      saveQuestion.mutate(body, {
        onSuccess: resetQuestion,
        onError: (err) => setError(err.message),
      });
    },
  };

  return (
    <>
      <PageStyle css={AdminCss} />
      <AdminView v={v} />
      {error && tab === "questions" && (
        <div role="alert" style={{ position: "fixed", bottom: 24, left: "50%", transform: "translateX(-50%)", padding: "12px 18px", borderRadius: 10, background: "#8E1626", color: "#FFFFFF", fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 600, zIndex: 50 }}>
          {error}
        </div>
      )}
    </>
  );
}

type Ops = ReturnType<typeof useAdminMutation>;

function QuizForm({ row, ops, onDone }: { row: AdminQuiz | null; ops: Ops; onDone: () => void }) {
  const [prompt, setPrompt] = useState(row?.prompt ?? "");
  const [options, setOptions] = useState(row?.options.join("\n") ?? "");
  const [correct, setCorrect] = useState(row?.correct_index ?? 0);
  const [explanation, setExplanation] = useState(row?.explanation ?? "");
  const [category, setCategory] = useState(row?.category ?? "Nutrition");
  const list = options.split("\n").map((o) => o.trim()).filter(Boolean);
  return (
    <SideForm
      title={row ? "Edit quiz question" : "New quiz question"}
      busy={ops.save.isPending}
      error={ops.save.error?.message}
      saveLabel={row ? "Save changes" : "Add question"}
      onCancel={row ? onDone : undefined}
      onSubmit={() => ops.save.mutate({ id: row?.id, prompt, options: list, correct_index: Math.min(correct, list.length - 1), explanation, category }, { onSuccess: onDone })}
    >
      <Field label="Question"><input value={prompt} onChange={(e) => setPrompt(e.target.value)} style={field} /></Field>
      <Field label="Options, one per line"><textarea value={options} onChange={(e) => setOptions(e.target.value)} rows={4} style={{ ...field, padding: "10px 14px" }} /></Field>
      <Field label="Correct option">
        <select value={correct} onChange={(e) => setCorrect(Number(e.target.value))} style={field}>
          {list.map((o, i) => <option key={i} value={i}>{o}</option>)}
        </select>
      </Field>
      <Field label="Why it is correct"><textarea value={explanation} onChange={(e) => setExplanation(e.target.value)} rows={3} style={{ ...field, padding: "10px 14px" }} /></Field>
      <Field label="Category"><input value={category} onChange={(e) => setCategory(e.target.value)} style={field} /></Field>
    </SideForm>
  );
}

function NewsForm({ row, ops, onDone }: { row: NewsArticle | null; ops: Ops; onDone: () => void }) {
  const [title, setTitle] = useState(row?.title ?? "");
  const [category, setCategory] = useState(row?.category ?? "Nutrition");
  const [summary, setSummary] = useState(row?.summary ?? "");
  const [body, setBody] = useState(row?.body ?? "");
  const [author, setAuthor] = useState(row?.author ?? "Platform team");
  return (
    <SideForm
      title={row ? "Edit article" : "New article"}
      busy={ops.save.isPending}
      error={ops.save.error?.message}
      saveLabel={row ? "Save changes" : "Publish article"}
      onCancel={row ? onDone : undefined}
      onSubmit={() => ops.save.mutate({ id: row?.id, title, category, summary, body, author }, { onSuccess: onDone })}
    >
      <Field label="Title"><input value={title} onChange={(e) => setTitle(e.target.value)} style={field} /></Field>
      <Field label="Category">
        <select value={category} onChange={(e) => setCategory(e.target.value)} style={field}>
          {["Nutrition", "Research", "Lifestyle", "Platform"].map((c) => <option key={c}>{c}</option>)}
        </select>
      </Field>
      <Field label="Summary"><textarea value={summary} onChange={(e) => setSummary(e.target.value)} rows={2} style={{ ...field, padding: "10px 14px" }} /></Field>
      <Field label="Article text"><textarea value={body} onChange={(e) => setBody(e.target.value)} rows={6} style={{ ...field, padding: "10px 14px" }} /></Field>
      <Field label="Author"><input value={author} onChange={(e) => setAuthor(e.target.value)} style={field} /></Field>
    </SideForm>
  );
}

function SideForm({ title, children, busy, error, saveLabel, onSubmit, onCancel }: {
  title: string; children: ReactNode; busy: boolean; error?: string; saveLabel: string; onSubmit: () => void; onCancel?: () => void;
}) {
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSubmit(); }} style={side}>
      <h2 style={sideTitle}>{title}</h2>
      {children}
      {error && <p role="alert" style={errorText}>{error}</p>}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
        <button type="submit" className="btn" disabled={busy} style={{ ...sideButton, flex: "1 1 160px", background: "#1657C4", color: "#FFFFFF", border: "none" }}>
          {busy ? "Saving…" : saveLabel}
        </button>
        {onCancel && <button type="button" className="sm" onClick={onCancel} style={sideButton}>Cancel</button>}
      </div>
    </form>
  );
}

function SideCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div style={side}>
      <h2 style={sideTitle}>{title}</h2>
      {children}
    </div>
  );
}

function SideNote({ title, children }: { title: string; children: ReactNode }) {
  return (
    <SideCard title={title}>
      <p style={{ margin: 0, fontSize: 15, lineHeight: 1.5, color: "#4B5B6E" }}>{children}</p>
    </SideCard>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 14, fontWeight: 600 }}>{label}{children}</label>;
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", gap: 12, padding: "10px 0", borderTop: "1px solid #E6EBF2", fontSize: 15 }}>
      <span style={{ color: "#4B5B6E" }}>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

const side: CSSProperties = {
  flex: "1 1 340px", display: "flex", flexDirection: "column", gap: 16, padding: 24, borderRadius: 14,
  background: "#FFFFFF", border: "1px solid #DCE3EC", boxShadow: "0 1px 2px rgba(11,31,51,0.05)", animation: "rise .35s both",
};
const sideTitle: CSSProperties = { margin: 0, fontFamily: "'Plus Jakarta Sans', sans-serif", fontSize: 19, letterSpacing: "-0.01em" };
const field: CSSProperties = {
  minHeight: 48, padding: "0 14px", borderRadius: 10, border: "1px solid #8493A6", background: "#FFFFFF",
  font: "inherit", fontSize: 15, fontWeight: 400, color: "#0B1F33",
};
const sideButton: CSSProperties = {
  minHeight: 48, padding: "0 20px", borderRadius: 10, background: "#FFFFFF", color: "#0B1F33",
  border: "1px solid #8493A6", font: "inherit", fontWeight: 600, cursor: "pointer",
};
const errorText: CSSProperties = { margin: 0, fontSize: 14, color: "#8E1626" };
