import { apiGet, apiPost } from "@/api/client";
import type { BusinessUnit } from "@/api/types";

// The search on Our Offerings (backend: api/v1/knowledge_search.py).

export type SourceKind = "card" | "passage" | "offering";

// A copy of something the answer cited (or, when it failed, something that matched), as it was
// when the answer was written.
export type SearchSource = {
  label: string; // K3 or O2, as written in the answer
  number: number | null; // passages and cards: 1, 2, ...; offerings have none
  kind: SourceKind;
  title: string; // the document's or the offering's name
  text: string;
  locator: string;
  quote: string;
  document_id: string | null;
  version: number | null;
  product_id: string | null;
};

export type FitOffering = {
  label: string;
  product_id: string;
  name: string;
  why: string;
  sources: string[];
};

export type Proof = {
  statement: string;
  client: string | null;
  industry: string | null;
  sources: string[];
};

export type Step = { step: string; sources: string[] };

export type SearchAnswer = {
  headline?: string; // one sentence (prompt v2 on; empty on older answers)
  answer?: string;
  fit_offerings?: FitOffering[];
  proof?: Proof[];
  gaps?: string[];
  get_ready?: Step[];
  market_search?: string | null;
  quick_check_focus?: string | null;
  follow_ups?: string[];
  note?: string; // how the search went, e.g. "searching by words only"
};

export type SearchTurn = {
  id: string;
  position: number;
  question: string;
  status: "ok" | "failed";
  error: string | null;
  answer: SearchAnswer;
  sources: SearchSource[];
  created_at: string;
};

export type SearchThread = {
  id: string;
  title: string;
  business_units: BusinessUnit[];
  created_at: string;
  updated_at: string;
  turns: SearchTurn[];
  questions_left: number;
};

export type SearchSummary = {
  id: string;
  title: string;
  business_units: BusinessUnit[];
  questions: number;
  created_at: string;
  updated_at: string;
};

export function askSearch(
  question: string,
  businessUnits: BusinessUnit[],
): Promise<SearchThread> {
  return apiPost<SearchThread>("/knowledge-search", {
    question,
    business_units: businessUnits,
  });
}

export function askFollowUp(
  threadId: string,
  question: string,
): Promise<SearchThread> {
  return apiPost<SearchThread>(
    `/knowledge-search/${encodeURIComponent(threadId)}/turns`,
    { question },
  );
}

export function getSearch(threadId: string): Promise<SearchThread> {
  return apiGet<SearchThread>(
    `/knowledge-search/${encodeURIComponent(threadId)}`,
  );
}

export function searchHistory(
  query: string,
  offset: number,
  limit: number,
): Promise<{ items: SearchSummary[]; total: number }> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  if (query.trim()) params.set("q", query.trim());
  return apiGet(`/knowledge-search/history?${params.toString()}`);
}
