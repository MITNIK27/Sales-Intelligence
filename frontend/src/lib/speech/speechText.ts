// Spoken words made ready for the search box: no filler at the start ("um", "okay so"), single
// spaces, a capital first letter, and no longer than the box allows. A plain word list; no model.
// Used by every box with a microphone: the Our Offerings search, Quick Check, Market Discovery.

export const MAX_QUESTION_CHARS = 500;
// Fewer letters than this after tidying is not worth submitting (a cough, a stray "a"). Two, so a
// short company name such as "HP" still counts.
export const MIN_SPOKEN_CHARS = 2;

const FILLER =
  /^(?:um+|uh+|uhm+|er+|erm+|hmm+|ah+|okay so|ok so|okay|ok|so|well|right|hey|please)\b[\s,.]*/i;

export function tidySpeech(
  text: string,
  maxChars: number = MAX_QUESTION_CHARS,
): string {
  let out = text.replace(/\s+/g, " ").trim();
  for (let i = 0; i < 5; i++) {
    const next = out.replace(FILLER, "");
    if (next === out) break;
    out = next;
  }
  if (out.length > maxChars) {
    const cut = out.slice(0, maxChars);
    const space = cut.lastIndexOf(" ");
    out = space > maxChars / 2 ? cut.slice(0, space) : cut;
  }
  return out ? out[0].toUpperCase() + out.slice(1) : "";
}

export function worthSearching(text: string): boolean {
  return tidySpeech(text).length >= MIN_SPOKEN_CHARS;
}

// Spoken words added after what was already in the box.
export function joinSpoken(before: string, spoken: string): string {
  return [before.trim(), spoken.trim()].filter(Boolean).join(" ");
}

// What the box holds when listening ends. `before` is the box when the microphone was pressed and
// `base` what spoken words go after (the same text, or "" when they replace it). Only the spoken
// part is tidied, and cut to the room left: typed text stays exactly as typed, line breaks too.
// Nothing heard, or no room left, puts the box back as it was.
export function boxAfterSpeech(
  before: string,
  base: string,
  spoken: string,
  maxChars: number = MAX_QUESTION_CHARS,
): string {
  const kept = base.trim();
  const room = maxChars - (kept ? kept.length + 1 : 0);
  const words = room > 0 ? tidySpeech(spoken, room) : "";
  return words ? joinSpoken(kept, words) : before;
}
