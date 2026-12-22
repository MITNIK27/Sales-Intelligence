// Speaking a question instead of typing it, with the browser's own speech-to-text (the Web Speech
// API). No model of ours is called and no token is spent: the words come back as text and go into
// the search box, and nothing is searched until the person submits. Chrome turns the speech into
// text on Google's servers and Edge on Microsoft's, unless the browser can do it on the computer
// itself, which is asked for whenever it is offered. Firefox has no speech-to-text, so there the
// microphone is simply not shown.
//
// Kept free of React so it can be tested with a fake recogniser; `useSpeech` wraps it.

// The parts of the browser's recogniser that are used here (no browser types are needed).
export type RecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  processLocally?: boolean;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

export type RecognitionEvent = {
  results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }>;
};

type RecognitionClass = {
  new (): RecognitionLike;
  // Chrome: whether speech in these languages can be turned into text on the computer itself.
  available?: (options: {
    langs: string[];
    processLocally: boolean;
  }) => Promise<string>;
};

export type Recogniser = {
  make: () => RecognitionLike;
  // Resolves true when this browser can recognise the language on the computer, without sending
  // the voice anywhere.
  onDevice: (lang: string) => Promise<boolean>;
};

// The browser's recogniser, or null when it has none (Firefox, older Safari, plain http).
export function findRecogniser(win: unknown): Recogniser | null {
  const scope = (win ?? {}) as {
    SpeechRecognition?: RecognitionClass;
    webkitSpeechRecognition?: RecognitionClass;
    isSecureContext?: boolean;
  };
  const Recognition = scope.SpeechRecognition ?? scope.webkitSpeechRecognition;
  if (!Recognition || scope.isSecureContext === false) return null;
  return {
    make: () => new Recognition(),
    onDevice: async (lang) => {
      if (typeof Recognition.available !== "function") return false;
      try {
        const answer = await Recognition.available({
          langs: [lang],
          processLocally: true,
        });
        return answer === "available";
      } catch {
        return false;
      }
    },
  };
}

// Browser error codes, in words a person can act on. "aborted" is our own stop and says nothing.
export function speechError(code: string): string | null {
  switch (code) {
    case "aborted":
      return null;
    case "not-allowed":
    case "service-not-allowed":
      return "The microphone is blocked. Allow it from the icon in the address bar, then try again.";
    case "no-speech":
      return "No speech was heard. Press the microphone and try again.";
    case "audio-capture":
      return "No microphone was found on this computer.";
    case "network":
      return "Speech could not be turned into text: the browser's speech service could not be reached.";
    case "language-not-supported":
      return "This browser cannot turn English (India) speech into text. Type the question instead.";
    default:
      return "Speech could not be turned into text. Type the question instead.";
  }
}

export type SpeechCallbacks = {
  // The words so far: the settled ones and the ones still being recognised.
  onText: (text: string) => void;
  onListening: (listening: boolean) => void;
  onError: (message: string) => void;
  // Listening ended. `search` is true only when the person pressed Search while listening; a pause,
  // Stop, the time limit or an error never searches: the words stay in the box for the person to
  // read, edit and submit.
  onFinished: (text: string, search: boolean) => void;
};

export type SpeechOptions = {
  lang: string;
  // With no word heard at all in this long, listening ends (the microphone is not left open).
  startMs: number;
  // Listening never lasts longer than this.
  maxMs: number;
};

export const SPEECH_DEFAULTS: SpeechOptions = {
  lang: "en-IN",
  startMs: 10000,
  maxMs: 120000,
};

type Timers = {
  set: (run: () => void, ms: number) => number;
  clear: (id: number) => void;
};

export class SpeechSession {
  private recognition: RecognitionLike | null = null;
  private text = "";
  private search = false;
  private failed = false;
  private waiting: number | null = null;
  private limit: number | null = null;

  constructor(
    private readonly recogniser: Recogniser,
    private readonly callbacks: SpeechCallbacks,
    private readonly timers: Timers,
    private readonly options: SpeechOptions = SPEECH_DEFAULTS,
  ) {}

  get listening(): boolean {
    return this.recognition !== null;
  }

  async start(): Promise<void> {
    if (this.recognition) return;
    const recognition = this.recogniser.make();
    recognition.lang = this.options.lang;
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    if (await this.recogniser.onDevice(this.options.lang)) {
      recognition.processLocally = true;
    }
    this.text = "";
    this.search = false;
    this.failed = false;
    recognition.onresult = (event) => this.heard(event);
    recognition.onerror = (event) => {
      const message = speechError(event.error);
      if (message === null) return;
      this.failed = true;
      this.callbacks.onError(message);
    };
    recognition.onend = () => this.ended();
    this.recognition = recognition;
    this.callbacks.onListening(true);
    this.limit = this.timers.set(() => this.finish(false), this.options.maxMs);
    this.waiting = this.timers.set(
      () => this.finish(false),
      this.options.startMs,
    );
    try {
      recognition.start();
    } catch {
      this.failed = true;
      this.callbacks.onError(speechError("other") ?? "");
      this.ended();
    }
  }

  // The person is done speaking: Search (`search` true) submits the words; Stop (false) keeps them
  // in the box to edit and submit when ready.
  finish(search: boolean): void {
    if (!this.recognition) return;
    this.search = search;
    this.recognition.stop();
  }

  // Leaving the page or closing the panel: stop at once and do nothing with the words.
  abort(): void {
    if (!this.recognition) return;
    this.search = false;
    const recognition = this.recognition;
    this.cleanUp();
    recognition.onend = null;
    recognition.abort();
  }

  private heard(event: RecognitionEvent): void {
    const parts: string[] = [];
    for (let i = 0; i < event.results.length; i++) {
      const result = event.results[i];
      if (result.length > 0) parts.push(result[0].transcript);
    }
    this.text = parts.join(" ").replace(/\s+/g, " ").trim();
    this.callbacks.onText(this.text);
    // Words were heard: pauses no longer end listening; the person stops it.
    if (this.waiting !== null) this.timers.clear(this.waiting);
    this.waiting = null;
  }

  private cleanUp(): void {
    if (this.waiting !== null) this.timers.clear(this.waiting);
    if (this.limit !== null) this.timers.clear(this.limit);
    this.waiting = null;
    this.limit = null;
    this.recognition = null;
    this.callbacks.onListening(false);
  }

  private ended(): void {
    if (!this.recognition) return;
    this.cleanUp();
    this.callbacks.onFinished(this.text, this.search && !this.failed);
  }
}
