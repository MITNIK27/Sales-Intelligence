import type { BusinessUnit, LibraryDocument, Product } from "@/api/types";
import { BUSINESS_UNIT_LABEL } from "@/features/drive/driveLabels";
import { kindOf } from "@/lib/offerings";
import { matchesSearch, searchWords } from "@/lib/search";

// The search in the Our Offerings header: one box over our documents and the offerings read from
// the website, with the results in three groups (documents, services, products). A plain word
// match, no model: the "Ask what we can offer" panel is the one that writes answers.

export type DocumentHit = {
  doc: LibraryDocument;
  // Where it sits: "Case studies / BFSI · Salesforce · linked to Agentforce".
  where: string;
  // A short piece of the summary around the first word found, when the summary holds one.
  snippet: string | null;
};

export type OfferingHit = {
  product: Product;
  snippet: string | null;
};

export type OfferingsResults = {
  documents: DocumentHit[];
  services: OfferingHit[];
  products: OfferingHit[];
  total: number;
};

// Best first: every word in the name, then some, then none (found elsewhere); then by name.
function nameRank(name: string, words: string[]): number {
  const lower = name.toLowerCase();
  const found = words.filter((word) => lower.includes(word)).length;
  if (found === words.length) return 0;
  return found > 0 ? 1 : 2;
}

function byRank<T>(items: T[], name: (item: T) => string, words: string[]) {
  return [...items].sort(
    (a, b) =>
      nameRank(name(a), words) - nameRank(name(b), words) ||
      name(a).localeCompare(name(b)),
  );
}

// About `radius` characters either side of the first word found, cut at spaces, with "…" where
// text was left out. Null when no word is in the text.
export function snippetAround(
  text: string | null | undefined,
  query: string,
  radius = 70,
): string | null {
  if (!text) return null;
  const flat = text.replace(/\s+/g, " ").trim();
  const lower = flat.toLowerCase();
  const at = searchWords(query)
    .map((word) => lower.indexOf(word))
    .filter((index) => index >= 0)
    .sort((a, b) => a - b)[0];
  if (at === undefined) return null;
  let start = Math.max(0, at - radius);
  let end = Math.min(flat.length, at + radius);
  if (start > 0) {
    const space = flat.indexOf(" ", start);
    if (space !== -1 && space < at) start = space + 1;
  }
  if (end < flat.length) {
    const space = flat.lastIndexOf(" ", end);
    if (space > at) end = space;
  }
  return `${start > 0 ? "…" : ""}${flat.slice(start, end)}${end < flat.length ? "…" : ""}`;
}

function areaLabel(unit: BusinessUnit | null | undefined): string | null {
  return unit ? BUSINESS_UNIT_LABEL[unit] : null;
}

export function searchOfferings(
  query: string,
  documents: LibraryDocument[],
  products: Product[],
): OfferingsResults {
  const words = searchWords(query);
  if (words.length === 0)
    return { documents: [], services: [], products: [], total: 0 };

  const docHits = documents
    .filter((doc) =>
      matchesSearch(query, [
        doc.name,
        doc.original_filename,
        doc.folder,
        areaLabel(doc.business_unit),
        doc.summary,
        ...doc.offerings.map((offering) => offering.name),
      ]),
    )
    .map((doc) => ({
      doc,
      where: [
        doc.folder,
        areaLabel(doc.business_unit),
        doc.offerings.length > 0
          ? `linked to ${doc.offerings.map((o) => o.name).join(", ")}`
          : null,
      ]
        .filter(Boolean)
        .join(" · "),
      snippet: snippetAround(doc.summary, query),
    }));

  const offeringHits = products
    .filter((product) => product.status !== "archived")
    .filter((product) =>
      matchesSearch(query, [
        product.name,
        product.description,
        product.source_url,
      ]),
    )
    .map((product) => ({
      product,
      snippet: snippetAround(product.description, query),
    }));

  const ranked = byRank(offeringHits, (hit) => hit.product.name, words);
  const services = ranked.filter((hit) => kindOf(hit.product) === "service");
  const productsOnly = ranked.filter(
    (hit) => kindOf(hit.product) === "product",
  );
  const docs = byRank(docHits, (hit) => hit.doc.name, words);
  return {
    documents: docs,
    services,
    products: productsOnly,
    total: docs.length + services.length + productsOnly.length,
  };
}

// Pieces of `text` with the searched words marked, for showing a result.
export function markWords(
  text: string,
  query: string,
): { text: string; marked: boolean }[] {
  const words = searchWords(query).map((word) =>
    word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"),
  );
  if (words.length === 0 || !text) return [{ text, marked: false }];
  // Splitting on a captured pattern alternates: text, match, text, match, ...
  return text
    .split(new RegExp(`(${words.join("|")})`, "i"))
    .map((part, index) => ({ text: part, marked: index % 2 === 1 }))
    .filter((part) => part.text !== "");
}
