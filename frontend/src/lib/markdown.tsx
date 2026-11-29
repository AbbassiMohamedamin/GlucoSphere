import { Fragment, type ReactNode } from "react";

import { Icon, IconBadge, type IconName } from "@/components/template/Icons";

/**
 * Chat replies, formatted: headings with icons, styled bullets and numbered
 * steps, warning callouts, bold and italic, and simple tables.
 *
 * Builds React elements, never HTML strings, so a model reply cannot inject
 * markup or scripts.
 */
export function Markdownish({ text }: { text: string }) {
  const lines = text.replace(/\r/g, "").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  const key = () => blocks.length;

  while (i < lines.length) {
    const line = lines[i].trimEnd();

    if (!line.trim() || /^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      i++;
      continue;
    }

    // Table: a header row, a |---| divider, then rows.
    if (line.includes("|") && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1] ?? "")) {
      const rows: string[][] = [];
      const cells = (row: string) => row.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      const head = cells(line);
      i += 2;
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) rows.push(cells(lines[i++]));
      blocks.push(<Table key={key()} head={head} rows={rows} />);
      continue;
    }

    // Heading: "# Title", or a line that is only bold ("**Title**" / "**Title:**").
    const heading = /^#{1,6}\s+(.+)$/.exec(line) ?? /^\s*\*\*([^*]+?)\*\*:?\s*$/.exec(line);
    if (heading) {
      const title = heading[1].replace(/[:：]\s*$/, "");
      const look = lookFor(title);
      if (look.callout) {
        // Warnings collect the lines under them into one highlighted box.
        const body: string[] = [];
        i++;
        while (i < lines.length && lines[i].trim() && !/^#{1,6}\s/.test(lines[i])) body.push(lines[i++]);
        blocks.push(<Callout key={key()} tone={look.callout} title={title} lines={body} />);
        continue;
      }
      blocks.push(
        <span key={key()} style={{ display: "flex", alignItems: "center", gap: 10, marginTop: blocks.length ? 6 : 0 }}>
          <IconBadge name={look.icon} tint={look.tint} ink={look.ink} size={28} />
          <strong style={{ fontSize: 15.5, letterSpacing: "-0.01em" }}>{inline(title)}</strong>
        </span>,
      );
      i++;
      continue;
    }

    // A single warning line ("⚠️ ...", "Important: ...", "Emergency: ...").
    const warning = /^\s*(?:⚠️?|❗|🚨)?\s*\**(important|warning|caution|emergency|urgent|note)\**\s*[:：-]\s*(.+)$/i.exec(line);
    if (warning) {
      const tone = /emergency|urgent/i.test(warning[1]) ? "danger" : /note/i.test(warning[1]) ? "info" : "warn";
      blocks.push(<Callout key={key()} tone={tone} title={cap(warning[1])} lines={[warning[2]]} />);
      i++;
      continue;
    }

    // Lists: collect consecutive items of the same kind.
    const bulletRe = /^\s*[-*•]\s+(.*)$/;
    const numberRe = /^\s*(\d+)[.)]\s+(.*)$/;
    if (bulletRe.test(line) || numberRe.test(line)) {
      const ordered = numberRe.test(line);
      const items: string[] = [];
      while (i < lines.length) {
        const m = ordered ? numberRe.exec(lines[i]) : bulletRe.exec(lines[i]);
        if (!m) {
          // A wrapped continuation line belongs to the previous item.
          if (lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && items.length) {
            items[items.length - 1] += ` ${lines[i].trim()}`;
            i++;
            continue;
          }
          break;
        }
        items.push(ordered ? m[2] : m[1]);
        i++;
      }
      blocks.push(ordered ? <Steps key={key()} items={items} /> : <Bullets key={key()} items={items} />);
      continue;
    }

    blocks.push(<span key={key()} style={{ display: "block" }}>{inline(line.replace(/^>\s?/, ""))}</span>);
    i++;
  }

  return <span style={{ display: "flex", flexDirection: "column", gap: 10, whiteSpace: "normal" }}>{blocks}</span>;
}

// --------------------------------------------------------------------------- //

type Tone = "info" | "warn" | "danger";

const LOOKS: Array<{ re: RegExp; icon: IconName; tint: string; ink: string; callout?: Tone }> = [
  { re: /emergenc|urgent|call (?:an? )?(?:ambulance|emergency)|seek (?:immediate|urgent)/i, icon: "siren", tint: "#FCEBED", ink: "#8E1626", callout: "danger" },
  { re: /warning|caution|important|careful|when to (?:see|call)|red flag|see (?:a|your) doctor/i, icon: "alert", tint: "#FDF0DF", ink: "#8A3F06", callout: "warn" },
  { re: /eye|retin|vision|sight/i, icon: "eye", tint: "#E8F0FC", ink: "#1657C4" },
  { re: /food|eat|diet|meal|carb|sugar|fib(?:re|er)|nutrition/i, icon: "leaf", tint: "#E3F4F1", ink: "#0F766E" },
  { re: /exercis|activit|walk|move|sport/i, icon: "activity", tint: "#E3F4F1", ink: "#0F766E" },
  { re: /medic|insulin|drug|dose|treat/i, icon: "pill", tint: "#E8F0FC", ink: "#1657C4" },
  { re: /heart|blood pressure|cholesterol/i, icon: "heart", tint: "#FCEBED", ink: "#C2283A" },
  { re: /you can|what helps|tips?|how to|steps?|next|lower|reduce|improve|action|do now/i, icon: "bulb", tint: "#E3F4F1", ink: "#0F766E" },
  { re: /can(?:'|no)t change|cannot change|fixed|not modifiable/i, icon: "layers", tint: "#EEF2F7", ink: "#4B5B6E" },
  { re: /your (?:score|risk|result)|about you|for you/i, icon: "user", tint: "#E8F0FC", ink: "#1657C4" },
  { re: /summary|in short|bottom line|key points?|takeaway/i, icon: "spark", tint: "#E8F0FC", ink: "#1657C4" },
  { re: /what (?:is|are|does)|means?|overview|about|why/i, icon: "info", tint: "#E8F0FC", ink: "#1657C4" },
];

function lookFor(title: string) {
  return LOOKS.find((l) => l.re.test(title)) ?? { icon: "spark" as IconName, tint: "#E8F0FC", ink: "#1657C4", callout: undefined };
}

const TONES: Record<Tone, { bg: string; bd: string; fg: string; icon: IconName }> = {
  info: { bg: "#E8F0FC", bd: "#B4C9EE", fg: "#0F3F92", icon: "info" },
  warn: { bg: "#FDF0DF", bd: "#F0C48A", fg: "#5C2A04", icon: "alert" },
  danger: { bg: "#FCEBED", bd: "#E9A6AF", fg: "#7A1220", icon: "siren" },
};

function Callout({ tone, title, lines }: { tone: Tone; title: string; lines: string[] }) {
  const t = TONES[tone];
  const items = lines.map((l) => l.replace(/^\s*[-*•]\s+|^\s*\d+[.)]\s+/, "").trim()).filter(Boolean);
  return (
    <span role={tone === "danger" ? "alert" : undefined} style={{ display: "flex", gap: 10, padding: "12px 14px", borderRadius: 12, background: t.bg, border: `1px solid ${t.bd}`, color: t.fg }}>
      <Icon name={t.icon} size={20} color={t.fg} style={{ marginTop: 1 }} />
      <span style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <strong>{inline(title)}</strong>
        {items.map((l, i) => <span key={i}>{inline(l)}</span>)}
      </span>
    </span>
  );
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 7 }}>
      {items.map((item, i) => (
        <li key={i} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
          <span aria-hidden="true" style={{ width: 7, height: 7, marginTop: 8, borderRadius: "50%", background: "#1657C4", flexShrink: 0 }} />
          <span>{inline(item)}</span>
        </li>
      ))}
    </ul>
  );
}

function Steps({ items }: { items: string[] }) {
  return (
    <ol style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 8 }}>
      {items.map((item, i) => (
        <li key={i} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
          <span aria-hidden="true" style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: 22, height: 22, borderRadius: "50%", background: "#1657C4", color: "#FFFFFF", fontSize: 12, fontWeight: 700, flexShrink: 0, marginTop: 1 }}>{i + 1}</span>
          <span>{inline(item)}</span>
        </li>
      ))}
    </ol>
  );
}

function Table({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <span style={{ display: "block", overflowX: "auto", borderRadius: 10, border: "1px solid #DCE3EC" }}>
      <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 14, background: "#FFFFFF" }}>
        <thead>
          <tr>{head.map((h, i) => <th key={i} style={{ textAlign: "left", padding: "8px 10px", background: "#EEF2F7", fontWeight: 700 }}>{inline(h)}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{r.map((c, j) => <td key={j} style={{ padding: "8px 10px", borderTop: "1px solid #E6EBF2", verticalAlign: "top" }}>{inline(c)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </span>
  );
}

function cap(s: string) {
  return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();
}

/** **bold**, *italic* / _italic_, `code`. A bold "Label:" at the start gets ink colour. */
function inline(text: string): ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|(?<![\w*])\*[^*\s][^*]*\*(?!\*)|(?<!\w)_[^_\s][^_]*_(?!\w))/g);
  return parts.map((part, i) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={i} style={{ color: "#0B1F33", fontWeight: 700 }}>{part.slice(2, -2)}</strong>;
    if (/^`[^`]+`$/.test(part)) return <code key={i} style={{ padding: "1px 5px", borderRadius: 5, background: "#EEF2F7", fontSize: "0.92em" }}>{part.slice(1, -1)}</code>;
    if (/^\*[^*]+\*$/.test(part) || /^_[^_]+_$/.test(part)) return <em key={i}>{part.slice(1, -1)}</em>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}
