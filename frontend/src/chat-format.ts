export function getAttachmentIcon(filename: string): string {
  if (/\.json$/i.test(filename)) return "⚙️";
  if (/\.pdf$/i.test(filename)) return "📕";
  if (/\.(docx?|rtf)$/i.test(filename)) return "📘";
  if (/\.(xlsx?|xlsm|csv)$/i.test(filename)) return "📊";
  return "📄";
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatInlineMarkdown(rawEscaped: string): string {
  const inlineCodes: string[] = [];
  let tokenized = rawEscaped.replace(/`([^`\n]+)`/g, (_m, code) => {
    const idx = inlineCodes.length;
    inlineCodes.push(`<code>${code}</code>`);
    return `\uE001INL${idx}\uE001`;
  });

  tokenized = tokenized.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
  tokenized = tokenized.replace(/(^|[^\*])\*([^*\n]+?)\*(?!\*)/g, "$1<em>$2</em>");

  return tokenized.replace(/\uE001INL(\d+)\uE001/g, (_m, idx) => inlineCodes[Number(idx)] ?? "");
}

export function renderChatMarkdown(md: string): string {
  const normalized = (md || "").replace(/\r\n?/g, "\n").trim();
  if (!normalized) return "";

  const codeBlocks: string[] = [];
  const withPlaceholders = normalized.replace(/```[a-zA-Z0-9_-]*\n([\s\S]*?)```/g, (_m, code) => {
    const idx = codeBlocks.length;
    const cleanCode = code.replace(/\n$/, "");
    codeBlocks.push(`<pre><code>${escapeHtml(cleanCode)}</code></pre>`);
    return `\n\n\uE000BLK${idx}\uE000\n\n`;
  });

  const escaped = escapeHtml(withPlaceholders);
  const lines = escaped.split("\n");
  const out: string[] = [];
  let paragraphLines: string[] = [];
  let listType: "ul" | "ol" | null = null;
  let listItems: string[] = [];

  const flushParagraph = () => {
    if (!paragraphLines.length) return;
    out.push(`<p>${paragraphLines.map(formatInlineMarkdown).join("<br>")}</p>`);
    paragraphLines = [];
  };

  const flushList = () => {
    if (!listType || !listItems.length) {
      listType = null;
      listItems = [];
      return;
    }
    const itemsHtml = listItems.map((item) => `<li>${formatInlineMarkdown(item)}</li>`).join("");
    out.push(`<${listType}>${itemsHtml}</${listType}>`);
    listType = null;
    listItems = [];
  };

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      flushParagraph();
      flushList();
      continue;
    }

    const codePlaceholderMatch = trimmed.match(/^\uE000BLK(\d+)\uE000$/);
    if (codePlaceholderMatch) {
      flushParagraph();
      flushList();
      out.push(codeBlocks[Number(codePlaceholderMatch[1])] ?? "");
      continue;
    }

    if (/^(?:---+|\*\*\*+)$/.test(trimmed)) {
      flushParagraph();
      flushList();
      out.push("<hr>");
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      flushParagraph();
      flushList();
      const level = headingMatch[1].length;
      out.push(`<h${level}>${formatInlineMarkdown(headingMatch[2])}</h${level}>`);
      continue;
    }

    const quoteMatch = trimmed.match(/^&gt;\s?(.*)$/);
    if (quoteMatch) {
      flushParagraph();
      flushList();
      out.push(`<blockquote>${formatInlineMarkdown(quoteMatch[1])}</blockquote>`);
      continue;
    }

    const ulMatch = trimmed.match(/^(?:[-*•])\s+(.+)$/);
    if (ulMatch) {
      flushParagraph();
      if (listType !== "ul") {
        flushList();
        listType = "ul";
      }
      listItems.push(ulMatch[1]);
      continue;
    }

    const olMatch = trimmed.match(/^\d+[.)]\s+(.+)$/);
    if (olMatch) {
      flushParagraph();
      if (listType !== "ol") {
        flushList();
        listType = "ol";
      }
      listItems.push(olMatch[1]);
      continue;
    }

    flushList();
    paragraphLines.push(trimmed);
  }

  flushParagraph();
  flushList();

  return out.join("\n").replace(/\uE000BLK(\d+)\uE000/g, (_m, idx) => codeBlocks[Number(idx)] ?? "");
}

export function shouldCollapseChatReply(text: string): boolean {
  const clean = (text || "").trim();
  if (!clean) return false;
  return clean.length > 520 || clean.split(/\r?\n/).length > 8;
}

export interface ChatApiPayloadInput {
  message: string;
  persona: string;
  attachment: unknown;
  liveActive: boolean;
  liveWsReadyState?: number | null;
}

export interface ChatApiPayload {
  message: string;
  persona: string;
  attachment: unknown;
  live_active: boolean;
}

export function buildChatApiPayload(input: ChatApiPayloadInput): ChatApiPayload {
  const wsOpen = input.liveWsReadyState === 1;
  return {
    message: input.message,
    persona: input.persona,
    attachment: input.attachment,
    live_active: Boolean(input.liveActive && wsOpen),
  };
}

export interface ChatApiResponseShape {
  reply?: string;
  routed?: string;
  error?: string;
  code?: string;
}

export interface ChatApiOutcome {
  ok: boolean;
  routedToLive: boolean;
  reply: string;
  error: string;
}

export function interpretChatApiResponse(
  resOk: boolean,
  data: ChatApiResponseShape | null | undefined
): ChatApiOutcome {
  const safeData = data ?? {};
  const defaultErr =
    "A chave API bateu no rate limit sem cota disponível. Troque a chave API ou aguarde algum tempo.";
  if (!resOk) {
    return {
      ok: false,
      routedToLive: false,
      reply: "",
      error: safeData.error || defaultErr,
    };
  }
  if (safeData.routed === "live") {
    return {
      ok: true,
      routedToLive: true,
      reply: "",
      error: "",
    };
  }
  if (!safeData.reply) {
    return {
      ok: false,
      routedToLive: false,
      reply: "",
      error: safeData.error || defaultErr,
    };
  }
  return {
    ok: true,
    routedToLive: false,
    reply: safeData.reply,
    error: "",
  };
}
