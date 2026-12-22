// Spoken words made ready for the search box: no filler at the start ("um", "okay so"), single
// spaces, a capital first letter, and no longer than the box allows. A plain word list; no model.

export const MAX_QUESTION_CHARS = 500;
// Fewer letters than this after tidying is not a question: nothing is searched.
export const MIN_SPOKEN_CHARS = 3;

const FILLER =
  /^(?:um+|uh+|uhm+|er+|erm+|hmm+|ah+|okay so|ok so|okay|ok|so|well|right|hey|please)\b[\s,.]*/i;

export function tidySpeech(text: string): string {
  let out = text.replace(/\s+/g, " ").trim();
  for (let i = 0; i < 5; i++) {
    const next = out.replace(FILLER, "");
    if (next === out) break;
    out = next;
  }
  if (out.length > MAX_QUESTION_CHARS) {
    const cut = out.slice(0, MAX_QUESTION_CHARS);
    const space = cut.lastIndexOf(" ");
    out = space > MAX_QUESTION_CHARS / 2 ? cut.slice(0, space) : cut;
  }
  return out ? out[0].toUpperCase() + out.slice(1) : "";
}

export function worthSearching(text: string): boolean {
  return tidySpeech(text).length >= MIN_SPOKEN_CHARS;
}
