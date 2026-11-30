import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { apiUrl } from "@/api/client";
import { useArticle, useNews, useNewsCategories } from "@/api/hooks";
import type { NewsArticle } from "@/api/types";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { Spinner } from "@/components/template/ui";
import { NewsCss } from "@/template/css";
import { NewsView } from "@/template/News.view";

const TINTS: Record<string, { tint: string; art: "isNut" | "isRes" | "isLife" | "isPlat" }> = {
  Nutrition: { tint: "#E3F4F1", art: "isNut" },
  Research: { tint: "#E8F0FC", art: "isRes" },
  Lifestyle: { tint: "#FCEBED", art: "isLife" },
  Platform: { tint: "#EEF2F7", art: "isPlat" },
};

const date = (iso: string) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export default function News() {
  const { slug } = useParams();
  return (
    <>
      <PageStyle css={NewsCss} />
      {slug ? <Article slug={slug} /> : <List />}
    </>
  );
}

function List() {
  const [category, setCategory] = useState("All");
  const { data: categories } = useNewsCategories();
  const { data: articles, isLoading } = useNews(category);

  const list = articles ?? [];
  const [featured, ...rest] = list;

  const v = {
    header: <TopBar />,
    cats: ["All", ...(categories ?? [])].map((name) => {
      const on = name === category;
      return {
        key: name, name, on, pick: () => setCategory(name),
        bg: on ? "#0B1F33" : "#FFFFFF", fg: on ? "#FFFFFF" : "#0B1F33", bd: on ? "#0B1F33" : "#B6C2D1",
      };
    }),
    featured: featured
      ? {
          href: `/news/${featured.slug}`,
          image: apiUrl(featured.image_url),
          noImage: !featured.image_url,
          cat: featured.category,
          title: featured.title,
          summary: featured.summary,
          meta: `${featured.author} · ${date(featured.published_at)} · ${featured.read_minutes} min read`,
        }
      : {
          href: "/news", noImage: true, cat: category,
          title: isLoading ? "Loading articles…" : "No articles in this category yet",
          summary: "", meta: "",
        },
    articles: rest.map((a) => card(a)),
  };
  return <NewsView v={v} />;
}

function card(a: NewsArticle) {
  const look = TINTS[a.category] ?? TINTS.Platform;
  const image = apiUrl(a.image_url);
  return {
    key: a.id,
    href: `/news/${a.slug}`,
    image,
    tint: look.tint,
    isNut: !image && look.art === "isNut",
    isRes: !image && look.art === "isRes",
    isLife: !image && look.art === "isLife",
    isPlat: !image && look.art === "isPlat",
    cat: a.category,
    title: a.title,
    date: date(a.published_at),
    read: `${a.read_minutes} min read`,
  };
}

function Article({ slug }: { slug: string }) {
  const { data: article, isLoading, error } = useArticle(slug);
  const image = apiUrl(article?.image_url);
  return (
    <div style={{ fontFamily: "'Plus Jakarta Sans', system-ui, sans-serif", color: "#0B1F33", background: "#F5F7FA", minHeight: "100vh" }}>
      <TopBar />
      <main style={{ maxWidth: 760, margin: "0 auto", padding: "32px 20px 64px", display: "flex", flexDirection: "column", gap: 20 }}>
        <Link to="/news" style={{ alignSelf: "flex-start", display: "inline-flex", alignItems: "center", minHeight: 44, fontWeight: 600 }}>← All news</Link>
        {isLoading && <Spinner label="Loading article" />}
        {error && <p role="alert">This article could not be found.</p>}
        {article && (
          <article style={{ display: "flex", flexDirection: "column", gap: 18, animation: "rise .5s both" }}>
            <span style={{ alignSelf: "flex-start", padding: "3px 10px", borderRadius: 999, background: "#E8F0FC", color: "#1657C4", fontSize: 13, fontWeight: 600 }}>{article.category}</span>
            <h1 style={{ margin: 0, fontFamily: "'Instrument Serif', serif", fontWeight: 400, fontSize: "clamp(34px, 6vw, 48px)", lineHeight: 1.05, letterSpacing: "-0.01em" }}>{article.title}</h1>
            <p style={{ margin: 0, fontSize: 14, color: "#4B5B6E" }}>
              {article.author} · {date(article.published_at)} · {article.read_minutes} min read
            </p>
            {image && (
              <figure style={{ margin: 0, display: "flex", flexDirection: "column", gap: 6 }}>
                <img src={image} alt="" style={{ width: "100%", maxHeight: 420, objectFit: "cover", borderRadius: 14, background: "#EEF2F7" }} />
                {article.image_credit && <figcaption style={{ fontSize: 12, color: "#4B5B6E" }}>Photo: {article.image_credit}</figcaption>}
              </figure>
            )}
            <p style={{ margin: 0, fontSize: 18, lineHeight: 1.6, color: "#24364A", fontWeight: 500 }}>{article.summary}</p>
            {(article.body ?? "").split(/\n{2,}/).filter(Boolean).map((para, i) => (
              <p key={i} style={{ margin: 0, fontSize: 16, lineHeight: 1.7 }}>{para}</p>
            ))}
            <p style={{ margin: "12px 0 0", padding: 16, borderRadius: 12, background: "#EEF2F7", fontSize: 14, color: "#4B5B6E", lineHeight: 1.5 }}>
              General information, not medical advice. Talk to your doctor before changing your treatment.
            </p>
          </article>
        )}
      </main>
    </div>
  );
}
