import type { PitchChain, PitchProof, PitchSignal } from "@/api/types";

// Pure helpers for the pitch panel: what each row says and where it came from. Kept apart from
// the component so they can be tested without a browser.

export type PitchRow = {
  key: "signal" | "need" | "offering" | "proof" | "ask";
  label: string;
  text: string | null; // null: the link is missing
  // Where it came from, as a person reads it ("News, 14 Oct 2026").
  source: string | null;
  url: string | null;
  quote: string | null;
  tag: string | null; // "Verified" / "Our inference" / fit band
  // What it can be swapped for, in the order the server keeps them (the index is what is sent).
  options: PitchOption[];
};

// One alternative for the signal or the proof, described fully enough to choose it from the list.
export type PitchOption = {
  kind: "signal" | "proof";
  index: number;
  text: string;
  source: string | null;
  url: string | null;
  quote: string | null;
  tag: string | null;
  // For a signal: the need that comes with it, or null when none could be written for that fact.
  need: string | null;
  needTag: string | null;
};

export const PITCH_STATUS_LABEL: Record<PitchChain["status"], string> = {
  proposed: "Ready to review",
  incomplete: "Something is missing",
  approved: "Approved",
  discarded: "Set aside",
};

const BAND_LABEL: Record<string, string> = {
  strong: "Strong fit",
  potential: "Possible fit",
  weak: "Weak fit",
  insufficient_evidence: "Not enough evidence",
};

export function shortDate(value: string | null | undefined): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value.slice(0, 10) || null;
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function signalSource(signal: PitchSignal): string {
  const when = shortDate(signal.date);
  return when ? `${signal.source_label}, ${when}` : signal.source_label;
}

export function proofSource(proof: PitchProof): string {
  if (proof.source === "drive") {
    const parts = [`From Drive: ${proof.document_name}`, proof.locator];
    const changed = shortDate(proof.source_modified_at ?? null);
    if (changed) parts.push(`updated ${changed}`);
    return parts.filter(Boolean).join(", ");
  }
  const parts = [proof.document_name, proof.locator];
  const uploaded = shortDate(proof.uploaded_at);
  if (uploaded) parts.push(`uploaded ${uploaded}`);
  return parts.filter(Boolean).join(", ");
}

export function proofText(proof: PitchProof): string {
  const who = [proof.client, proof.industry].filter(Boolean).join(", ");
  return who ? `${proof.statement} (${who})` : proof.statement;
}

function needTag(need: PitchSignal["need"]): string | null {
  return need ? (need.verified ? "Verified" : "Our inference") : null;
}

function proofTag(proof: PitchProof): string {
  return proof.kind === "result" ? "Result" : "Case study";
}

export function signalOptions(signals: PitchSignal[]): PitchOption[] {
  return signals.map((s, index) => ({
    kind: "signal" as const,
    index,
    text: s.text,
    source: signalSource(s),
    url: s.url,
    quote: s.quote && s.quote !== s.text ? s.quote : null,
    tag: null,
    need: s.need?.text ?? null,
    needTag: needTag(s.need),
  }));
}

export function proofOptions(proofs: PitchProof[]): PitchOption[] {
  return proofs.map((p, index) => ({
    kind: "proof" as const,
    index,
    text: proofText(p),
    source: proofSource(p),
    url: null,
    quote: p.quote && p.quote !== p.statement ? p.quote : null,
    tag: proofTag(p),
    need: null,
    needTag: null,
  }));
}

export function pitchRows(chain: PitchChain): PitchRow[] {
  const { signal, need, offering, proof, ask } = chain.links;
  const s = signal.chosen;
  const p = proof.chosen;
  return [
    {
      key: "signal",
      label: "Signal",
      text: s?.text ?? null,
      source: s ? signalSource(s) : null,
      url: s?.url ?? null,
      quote: s?.quote && s.quote !== s.text ? s.quote : null,
      tag: null,
      options: signalOptions(signal.alternatives),
    },
    {
      key: "need",
      label: "Likely need",
      text: need?.text ?? null,
      source: null,
      url: null,
      quote: null,
      tag: needTag(need),
      options: [],
    },
    {
      key: "offering",
      label: "Our offering",
      text: offering.name,
      source: offering.reasoning,
      url: null,
      quote: null,
      tag: offering.band ? (BAND_LABEL[offering.band] ?? offering.band) : null,
      options: [],
    },
    {
      key: "proof",
      label: "Proof",
      text: p ? proofText(p) : null,
      source: p ? proofSource(p) : null,
      url: p?.source === "drive" ? (p.source_url ?? null) : null,
      quote: p?.quote && p.quote !== p.statement ? p.quote : null,
      tag: p ? proofTag(p) : null,
      options: proofOptions(proof.alternatives),
    },
    {
      key: "ask",
      label: "The ask",
      text: ask.text,
      source: ask.edited ? "Edited by you" : null,
      url: null,
      quote: null,
      tag: null,
      options: [],
    },
  ];
}

export function isEditable(chain: PitchChain): boolean {
  return chain.status === "proposed" || chain.status === "incomplete";
}

// The chain as plain talking points, for a rep who wants to write the email themselves.
export function talkingPoints(chain: PitchChain): string {
  return pitchRows(chain)
    .filter((row) => row.text)
    .map((row) => {
      const source = row.source ? ` (${row.source})` : "";
      const url = row.url ? ` ${row.url}` : "";
      return `${row.label}: ${row.text}${source}${url}`;
    })
    .join("\n");
}
