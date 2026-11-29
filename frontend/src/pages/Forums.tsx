import { useRef, useState, type CSSProperties } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { useAuth } from "@/app/auth";
import { apiUrl } from "@/api/client";
import {
  useCreatePost,
  useCreateTopic,
  usePosts,
  useToggleLike,
  useTopics,
  useUploadImage,
} from "@/api/hooks";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { ago, avatarFor, initials } from "@/lib/plain";
import { ForumsCss } from "@/template/css";
import { ForumsView } from "@/template/Forums.view";

const DEFAULT_CATEGORIES = ["Food and recipes", "Devices", "Newly diagnosed", "Sport and activity"];

export default function Forums() {
  const { topicId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { data: topics } = useTopics();
  const { data: posts } = usePosts(topicId ?? null);
  const createPost = useCreatePost(topicId ?? "");
  const like = useToggleLike();

  const [category, setCategory] = useState("All");
  const [q, setQ] = useState("");
  const [draft, setDraft] = useState("");
  const [composing, setComposing] = useState(false);
  const [replyImage, setReplyImage] = useState<{ name: string; url: string } | null>(null);

  const all = topics ?? [];
  const categories = Array.from(new Set([...DEFAULT_CATEGORIES, ...all.map((t) => t.category)]));
  const needle = q.trim().toLowerCase();
  const shown = all.filter(
    (t) =>
      (category === "All" || t.category === category) &&
      (!needle || t.title.toLowerCase().includes(needle) || t.body.toLowerCase().includes(needle)),
  );
  const current = all.find((t) => t.id === topicId);
  const me = user ? `${user.first_name} ${user.last_name}`.trim() : "you";

  const v = {
    header: <TopBar />,
    newTopicLabel: composing ? "Close the form" : "Start a topic",
    toggleComposer: () => {
      if (topicId) navigate("/forums");
      setComposing(!composing || Boolean(topicId));
    },
    cats: ["All", ...categories].map((name) => {
      const on = name === category;
      return {
        key: name, name: name === "All" ? "All topics" : name, on,
        count: name === "All" ? all.length : all.filter((t) => t.category === name).length,
        pick: () => {
          setCategory(name);
          if (topicId) navigate("/forums");
        },
        bg: on ? "#E8F0FC" : "transparent", fg: on ? "#1657C4" : "#0B1F33", fw: on ? "700" : "500",
      };
    }),
    listView: !topicId,
    threadView: Boolean(topicId),
    composer: composing ? (
      <Composer categories={categories} initial={category === "All" ? categories[0] : category} onDone={(id) => { setComposing(false); navigate(`/forums/${id}`); }} />
    ) : null,
    q,
    setQ: (e: React.ChangeEvent<HTMLInputElement>) => setQ(e.target.value),
    threads: shown.map((t) => {
      const look = avatarFor(t.author_name);
      return {
        key: t.id,
        open: () => navigate(`/forums/${t.id}`),
        tint: look.tint, ink: look.ink,
        initials: initials(t.author_name),
        title: t.title,
        author: t.is_mine ? "You" : t.author_name ?? "A member",
        cat: t.category,
        when: ago(t.last_activity_at ?? t.created_at),
        image: apiUrl(t.image_url),
        count: t.reply_count,
      };
    }),
    noResults: Boolean(topics) && shown.length === 0,
    back: () => navigate("/forums"),
    cur: current
      ? (() => {
          const look = avatarFor(current.author_name);
          const replies = (posts ?? []).length;
          return {
            cat: current.category,
            title: current.title,
            tint: look.tint, ink: look.ink,
            initials: initials(current.author_name),
            author: current.is_mine ? "You" : current.author_name ?? "A member",
            when: ago(current.created_at),
            body: current.body,
            image: apiUrl(current.image_url),
            replyLabel: `${replies} ${replies === 1 ? "reply" : "replies"}`,
            posts: (posts ?? []).map((p) => {
              const pl = avatarFor(p.author_name);
              return {
                key: p.id,
                bg: p.is_mine ? "#F5F9FF" : "#FFFFFF",
                bd: p.is_mine ? "#B4C9EE" : "#DCE3EC",
                tint: pl.tint, ink: pl.ink,
                initials: initials(p.author_name),
                author: p.is_mine ? "You" : p.author_name ?? "A member",
                when: ago(p.created_at),
                text: p.body,
                image: apiUrl(p.image_url),
                liked: p.liked_by_me,
                like: () => like.mutate(p.id),
                likeLabel: `${p.liked_by_me ? "Liked" : "Like"} · ${p.like_count}`,
                likeBg: p.liked_by_me ? "#FCEBED" : "#FFFFFF",
                likeBd: p.liked_by_me ? "#E9A9B1" : "#B6C2D1",
                likeFg: p.liked_by_me ? "#8E1626" : "#0B1F33",
              };
            }),
          };
        })()
      : { title: topics ? "Topic not found" : "Loading…", posts: [] },
    draft,
    setDraft: (e: React.ChangeEvent<HTMLTextAreaElement>) => setDraft(e.target.value),
    replyPhoto: <PhotoPicker value={replyImage} onChange={setReplyImage} />,
    me,
    post: (e: React.FormEvent) => {
      e.preventDefault();
      if (!draft.trim() || !topicId || createPost.isPending) return;
      createPost.mutate(
        { body: draft.trim(), image_name: replyImage?.name ?? null },
        { onSuccess: () => { setDraft(""); setReplyImage(null); } },
      );
    },
  };

  return (
    <>
      <PageStyle css={ForumsCss} />
      <ForumsView v={v} />
    </>
  );
}

function Composer({ categories, initial, onDone }: { categories: string[]; initial: string; onDone: (id: string) => void }) {
  const create = useCreateTopic();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [category, setCategory] = useState(initial);
  const [image, setImage] = useState<{ name: string; url: string } | null>(null);
  const ok = title.trim().length >= 4 && body.trim().length >= 10;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!ok) return;
        create.mutate(
          { title: title.trim(), body: body.trim(), category, image_name: image?.name ?? null },
          { onSuccess: (topic) => onDone(topic.id) },
        );
      }}
      style={{ display: "flex", flexDirection: "column", gap: 12, padding: 20, borderRadius: 14, background: "#FFFFFF", border: "1px solid #DCE3EC", boxShadow: "0 1px 2px rgba(11,31,51,0.05)", animation: "rise .35s both" }}
    >
      <h2 style={{ margin: 0, fontSize: 18 }}>Start a topic</h2>
      <label style={labelStyle}>
        Title
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="What would you like to ask?" style={input} />
      </label>
      <label style={labelStyle}>
        Category
        <select value={category} onChange={(e) => setCategory(e.target.value)} style={input}>
          {categories.map((c) => <option key={c}>{c}</option>)}
        </select>
      </label>
      <label style={labelStyle}>
        Your message
        <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={4} placeholder="Share some detail so others can help" style={{ ...input, padding: "12px 14px", minHeight: 110 }} />
      </label>
      <PhotoPicker value={image} onChange={setImage} />
      {create.error && <p role="alert" style={{ margin: 0, color: "#8E1626", fontSize: 14 }}>Not posted: {create.error.message}</p>}
      <button type="submit" className="btn" disabled={!ok || create.isPending} style={button}>
        {create.isPending ? "Posting…" : "Post topic"}
      </button>
    </form>
  );
}

/** Attach one photo. The server strips location data from it. */
function PhotoPicker({ value, onChange }: { value: { name: string; url: string } | null; onChange: (v: { name: string; url: string } | null) => void }) {
  const upload = useUploadImage();
  const ref = useRef<HTMLInputElement>(null);
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
      <input
        ref={ref} type="file" accept="image/jpeg,image/png,image/webp" hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) upload.mutate(file, { onSuccess: (r) => onChange({ name: r.image_name, url: apiUrl(r.image_url)! }) });
        }}
      />
      {value ? (
        <>
          <img src={value.url} alt="Photo to attach" style={{ width: 72, height: 54, objectFit: "cover", borderRadius: 8 }} />
          <button type="button" className="sm" onClick={() => onChange(null)} style={small}>Remove photo</button>
        </>
      ) : (
        <button type="button" className="sm" onClick={() => ref.current?.click()} disabled={upload.isPending} style={small}>
          {upload.isPending ? "Uploading…" : "Add a photo"}
        </button>
      )}
      {upload.error && <span role="alert" style={{ fontSize: 13, color: "#8E1626" }}>{upload.error.message}</span>}
      <span style={{ fontSize: 12, color: "#4B5B6E" }}>Location data is removed from photos.</span>
    </div>
  );
}

const labelStyle: CSSProperties = { display: "flex", flexDirection: "column", gap: 6, fontSize: 14, fontWeight: 600 };
const input: CSSProperties = {
  minHeight: 46, padding: "0 14px", borderRadius: 10, border: "1px solid #8493A6", background: "#FFFFFF",
  color: "#0B1F33", font: "inherit", fontSize: 15, fontWeight: 400,
};
const button: CSSProperties = {
  alignSelf: "flex-start", minHeight: 46, padding: "0 20px", borderRadius: 10, background: "#1657C4", color: "#FFFFFF",
  border: "none", font: "inherit", fontWeight: 600, cursor: "pointer",
};
const small: CSSProperties = {
  minHeight: 40, padding: "0 12px", borderRadius: 8, border: "1px solid #B6C2D1", background: "#FFFFFF",
  color: "#0B1F33", font: "inherit", fontSize: 14, fontWeight: 600, cursor: "pointer",
};
