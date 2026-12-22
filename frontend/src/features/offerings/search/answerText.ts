import type { SearchSource } from "@/features/offerings/search/api";

// Turning an answer's plain Markdown into something the screen can draw: paragraphs and lists,
// bold text, and the source labels ([K2], [O1]) that become citation chips. Only what the prompt
// asks for is understood; anything else stays as plain text, never as HTML.

export type Inline =
  | { kind: "text"; text: string; bold: boolean }
  | { kind: "cite"; label: string };

export type Block =
  { kind: "p"; parts: Inline[] } | { kind: "ul" | "ol"; items: Inline[][] };

const GROUP = /\[\s*([KO]\d+(?:\s*[,;]\s*[KO]\d+)*)\s*\]/g;
const LABEL = /[KO]\d+/g;
const BULLET = /^\s*[-*•]\s+/;
const NUMBERED = /^\s*\d+[.)]\s+/;
const HEADING = /^\s*#{1,6}\s+/;

function textParts(text: string): Inline[] {
  // **bold** spans; an unmatched ** is kept as written.
  const parts: Inline[] = [];
  const pieces = text.split(/(\*\*[^*]+\*\*)/g);
  for (const piece of pieces) {
    if (!piece) continue;
    const bold =
      piece.startsWith("**") && piece.endsWith("**") && piece.length > 4;
    parts.push({ kind: "text", text: bold ? piece.slice(2, -2) : piece, bold });
  }
  return parts;
}

// Offerings are named in the words themselves, so their labels are taken out of the text (with
// the space before them) rather than drawn; a group left empty goes entirely.
export function dropOfferingLabels(text: string): string {
  return text.replace(
    /\s*\[\s*([KO]\d+(?:\s*[,;]\s*[KO]\d+)*)\s*\]/g,
    (whole, group: string) => {
      const kept = (group.match(LABEL) ?? []).filter((l) => l.startsWith("K"));
      if (kept.length === 0) return "";
      const space = whole.match(/^\s*/)?.[0] ?? "";
      return `${space}[${kept.join(", ")}]`;
    },
  );
}

export function inlineParts(text: string): Inline[] {
  const parts: Inline[] = [];
  let last = 0;
  for (const match of text.matchAll(GROUP)) {
    const start = match.index ?? 0;
    // A footnote sits right against the word before it.
    parts.push(...textParts(text.slice(last, start).replace(/\s+$/, "")));
    for (const label of match[1].match(LABEL) ?? []) {
      parts.push({ kind: "cite", label });
    }
    last = start + match[0].length;
  }
  parts.push(...textParts(text.slice(last)));
  return parts;
}

export function answerBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let paragraph: string[] = [];

  function endParagraph() {
    if (paragraph.length) {
      blocks.push({ kind: "p", parts: inlineParts(paragraph.join(" ")) });
      paragraph = [];
    }
  }

  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) {
      endParagraph();
      continue;
    }
    const listKind = BULLET.test(line)
      ? "ul"
      : NUMBERED.test(line)
        ? "ol"
        : null;
    if (listKind) {
      endParagraph();
      const item = inlineParts(
        line.replace(listKind === "ul" ? BULLET : NUMBERED, ""),
      );
      const previous = blocks[blocks.length - 1];
      if (previous && previous.kind === listKind) previous.items.push(item);
      else blocks.push({ kind: listKind, items: [item] });
      continue;
    }
    if (HEADING.test(line)) {
      endParagraph();
      blocks.push({
        kind: "p",
        parts: inlineParts(line.replace(HEADING, "")).map((part) =>
          part.kind === "text" ? { ...part, bold: true } : part,
        ),
      });
      continue;
    }
    paragraph.push(line);
  }
  endParagraph();
  return blocks;
}

export function sourcesByLabel(
  sources: SearchSource[],
): Map<string, SearchSource> {
  return new Map(sources.map((source) => [source.label, source]));
}

// The passages and cards, numbered, for the list under an answer (offerings are shown by name).
export function numberedSources(sources: SearchSource[]): SearchSource[] {
  return sources
    .filter((s) => s.kind !== "offering" && s.number !== null)
    .sort((a, b) => (a.number ?? 0) - (b.number ?? 0));
}

// What the waiting line says. The steps follow the clock, not the server: the search and the
// reading are quick, writing takes most of the time.
export const SEARCH_STEPS = [
  "Searching our documents and offerings",
  "Reading what matched",
  "Writing the answer",
] as const;

export function searchStep(seconds: number): number {
  if (seconds < 2) return 0;
  if (seconds < 5) return 1;
  return 2;
}
