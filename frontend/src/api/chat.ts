import { request } from "./client";

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

export interface ChatOptions {
  mode: "health" | "guide";
  useProfile?: boolean;
  scanId?: string | null;
  page?: string;
  onText: (text: string) => void;
  /** The safety guard withdrew the reply so far; show this instead. */
  onReplace: (text: string) => void;
  signal?: AbortSignal;
}

export interface ChatDone {
  engine: "ai" | "reviewed" | "guard";
  sources: Array<{ type: string; name: string }>;
  degraded?: boolean;
  /** Set when a safety guard blocked the question or replaced the answer. */
  guard?: { stage: "input" | "output"; label: string };
}

/** Stream a reply from /chat (server-sent events over a POST). */
export async function streamChat(
  messages: ChatTurn[],
  options: ChatOptions,
): Promise<ChatDone> {
  const response = await request<Response>("/chat", {
    method: "POST",
    raw: true,
    signal: options.signal,
    body: {
      messages,
      mode: options.mode,
      use_profile: Boolean(options.useProfile),
      scan_id: options.scanId ?? null,
      page: options.page,
    },
  });
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let done: ChatDone = { engine: "reviewed", sources: [] };

  for (;;) {
    const { value, done: finished } = await reader.read();
    if (finished) break;
    buffer += decoder.decode(value, { stream: true });
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const line = buffer.slice(0, cut).replace(/^data: /, "");
      buffer = buffer.slice(cut + 2);
      if (!line.trim()) continue;
      const event = JSON.parse(line);
      if (event.type === "text") options.onText(event.text);
      if (event.type === "replace") options.onReplace(event.text);
      if (event.type === "done") done = event;
    }
  }
  return done;
}
