// The search boxes above lists (Companies, Role Categories, User Management, Our Offerings,
// Outreach). A plain word match, no model: every word typed must appear in at least one of the
// row's fields, in any case. Lists the browser already holds whole are filtered with this; lists
// paged by the server send the same words as `q` and the server matches them the same way.

// At most this many words are used; the server keeps to the same number.
export const MAX_SEARCH_WORDS = 8;

export function searchWords(text: string): string[] {
  return text
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, MAX_SEARCH_WORDS);
}

export function matchesSearch(
  text: string,
  fields: (string | null | undefined)[],
): boolean {
  const words = searchWords(text);
  if (words.length === 0) return true;
  const haystack = fields
    .filter((field): field is string => !!field)
    .map((field) => field.toLowerCase());
  return words.every((word) => haystack.some((field) => field.includes(word)));
}
