import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  findRecogniser,
  SpeechSession,
  type SpeechCallbacks,
} from "@/features/offerings/search/speech";

// Speaking into a search box: `start` listens, the words arrive through `onText` as they are
// recognised, and `onFinished` hears the words when listening ends and whether to search them.
// `supported` is false in browsers without speech-to-text, where no microphone is shown.
export function useSpeech(handlers: {
  onText: (text: string) => void;
  onFinished: (text: string, search: boolean) => void;
}) {
  const recogniser = useMemo(() => findRecogniser(window), []);
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(handlers);
  useEffect(() => {
    latest.current = handlers;
  });
  const session = useRef<SpeechSession | null>(null);

  // Leaving the page stops listening and does nothing with the words.
  useEffect(() => () => session.current?.abort(), []);

  const start = useCallback(() => {
    if (!recogniser) return;
    setError(null);
    const callbacks: SpeechCallbacks = {
      onText: (text) => latest.current.onText(text),
      onListening: setListening,
      onError: setError,
      onFinished: (text, search) => latest.current.onFinished(text, search),
    };
    session.current?.abort();
    session.current = new SpeechSession(recogniser, callbacks, {
      set: (run, ms) => window.setTimeout(run, ms),
      clear: (id) => window.clearTimeout(id),
    });
    void session.current.start();
  }, [recogniser]);

  const finish = useCallback((search: boolean) => {
    session.current?.finish(search);
  }, []);

  const abort = useCallback(() => {
    session.current?.abort();
  }, []);

  return {
    supported: recogniser !== null,
    listening,
    error,
    clearError: () => setError(null),
    start,
    finish,
    abort,
  };
}
