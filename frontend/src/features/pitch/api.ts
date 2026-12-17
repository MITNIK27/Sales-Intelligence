import { apiGet, apiPatch, apiPost } from "@/api/client";
import type { Draft, DraftType, PitchChain } from "@/api/types";

// Build the reasoning for one person and offering: one model call (the need sentences) and a
// search of our documents for proof. Nothing is written to the person.
export const buildPitchChain = (
  companyId: string,
  body: {
    contact_id: string;
    product_id: string;
    draft_type: DraftType;
    opportunity_id?: string | null;
  },
) => apiPost<PitchChain>(`/companies/${companyId}/pitch-chains`, body);

export const listPitchChains = (companyId: string, contactId: string) =>
  apiGet<PitchChain[]>(
    `/companies/${companyId}/pitch-chains?contact_id=${contactId}`,
  );

export const getPitchChain = (chainId: string) =>
  apiGet<PitchChain>(`/pitch-chains/${chainId}`);

// Use one of a link's stored alternatives; no model is called.
export const swapPitchLink = (
  chainId: string,
  link: "signal" | "proof",
  index: number,
) => apiPost<PitchChain>(`/pitch-chains/${chainId}/swap`, { link, index });

export const setPitchAsk = (chainId: string, text: string) =>
  apiPatch<PitchChain>(`/pitch-chains/${chainId}/ask`, { text });

export const approvePitchChain = (chainId: string, acceptGaps: boolean) =>
  apiPost<PitchChain>(`/pitch-chains/${chainId}/approve`, {
    accept_gaps: acceptGaps,
  });

export const discardPitchChain = (chainId: string) =>
  apiPost<PitchChain>(`/pitch-chains/${chainId}/discard`);

// Write the email from an approved chain only.
export const writeFromPitchChain = (companyId: string, chain: PitchChain) =>
  apiPost<Draft>(`/companies/${companyId}/drafts`, {
    contact_id: chain.contact_id,
    product_id: chain.product_id,
    draft_type: chain.draft_type,
    opportunity_id: chain.company_opportunity_id,
    pitch_chain_id: chain.id,
  });
