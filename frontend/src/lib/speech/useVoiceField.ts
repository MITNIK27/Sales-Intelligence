import { useRef } from "react";

import {
  boxAfterSpeech,
  joinSpoken,
  MAX_QUESTION_CHARS,
  worthSearching,
} from "@/lib/speech/speechText";
import { useSpeech } from "@/lib/speech/useSpeech";

// A microphone for one text box. Spoken words are added after whatever is already in the box (or
// replace it, for a box that holds one name) and fill it as they are recognised. Nothing is
// submitted until the person submits: the submit button in the listening bar, or the form's own
// button (call `submitWhileListening` from the form's submit handler). Stop, a pause or the time limit only ends listening; the words stay to edit.
//
// No model is called for the speech: it is the browser's own speech-to-text.
export function useVoiceField({
  value,
  setValue,
  onSubmit,
  maxChars = MAX_QUESTION_CHARS,
  replace = false,
}: {
  value: string;
  setValue: (text: string) => void;
  // Submit the box's words, as the form's own button would.
  onSubmit: (text: string) => void;
  // The box's own length limit.
  maxChars?: number;
  // Spoken words replace the box instead of being added (a company name, not a description).
  replace?: boolean;
}) {
  // What was in the box when the microphone was pressed, put back if nothing was heard.
  const before = useRef("");
  // What spoken words go after: the box's text, or nothing when they replace it.
  const base = useRef("");
  const speech = useSpeech({
    onText: (text) => setValue(joinSpoken(base.current, text)),
    onFinished: (text, submit) => {
      const joined = boxAfterSpeech(
        before.current,
        base.current,
        text,
        maxChars,
      );
      setValue(joined);
      if (submit && worthSearching(joined)) onSubmit(joined);
    },
  });

  function toggle() {
    if (speech.listening) {
      speech.finish(false);
      return;
    }
    before.current = value;
    base.current = replace ? "" : value.trim();
    speech.start();
  }

  // For the form's submit handler: true when the press was taken as "stop and submit what was
  // said", so the handler should do nothing more.
  function submitWhileListening(): boolean {
    if (!speech.listening) return false;
    speech.finish(true);
    return true;
  }

  return { ...speech, toggle, submitWhileListening };
}
