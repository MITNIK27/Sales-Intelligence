# ADR 0023: A search over our own material, on one "Our Offerings" page

**Status:** proposed
**Date:** 2026-12-22

## Context

What InfoBeans sells and has done is spread over two pages:
- **Our Offerings**: read from the website, with each change approved by a person.
- **Documents**: uploads and Google Drive files (ADR 0015, ADR 0021).

The only way to search the documents was a list of raw passages. A salesperson who wants to know
"what can we offer Indian insurers on Salesforce, and what proof do we have" had to read decks.
Taru asked for an internal search, in the spirit of the team's Google Gem and the Expona idea:
- ask a question in plain words;
- get an answer about how we can get ready for those companies;
- then go to Market Discovery or Quick Check to find the companies.

The owner decided the following (2026-12-22):
- The answer reads like Gemini or ChatGPT: a written answer with citations, a structured readiness
  part and follow-up questions.
- It uses only our own material, with no web search.
- Each person sees only their own earlier searches.
- The two pages become one, called "Our Offerings".
- Gemini writes the answer.

## Decision

1. **One page, `/offerings`.** The search sits at the top, with two tabs below: Documents and
   Website offerings. Each tab keeps everything it did before. `/documents` and `/products`
   redirect to the right tab and keep their other parameters, so `?document=` links from Briefs
   still open the document. The add and edit offering forms keep their own pages.
2. **Our material only.** Each question is answered from three sources:
   - the best matching knowledge cards and passages, found with the same hybrid search the rest of
     the app uses (`documents/retrieval.py`);
   - our approved offerings;
   - for a follow-up, the conversation so far.

   There is no web search. Facts about the market belong to Market Discovery and Quick Check, and
   the prompt forbids stating them.

   A follow-up is searched together with the first question, so it keeps its subject.

   An optional filter by business unit keeps documents in the chosen units, plus documents with no
   unit (most uploads).
3. **One Gemini call per question, and no other vendor (G1).** Passages can contain names. If
   Gemini is not set up, fails or takes longer than 60 seconds, no answer is written. The person
   sees the passages that matched instead.

   This differs from `generate_with_knowledge`, which asks again without the passages. Here the
   passages are the answer, so asking without them would invent one.
4. **Everything the model reads is fenced (G2):** passages, cards, offerings, earlier answers and
   the question.
5. **The code checks the answer before anyone sees it (G3).** It removes:
   - any label that was not in the prompt;
   - any offering that was not listed;
   - proof without a valid source;
   - proof with a figure none of its sources contain (the same check as knowledge cards).

   An answer with nothing left is a failed turn.
6. **Each answer is kept as it was.** A turn stores:
   - the checked answer;
   - a copy of every source it cited (document name, place, quoted text);
   - the model and the prompt version (G9).

   An earlier search therefore reads the same after a document changes or is removed. Two tables
   hold this, `knowledge_threads` and `knowledge_turns`. Each person sees only their own.
7. **Bounded cost (G8).** Each person can ask 50 questions in any 24 hours
   (`KNOWLEDGE_SEARCH_DAILY_LIMIT`; 0 switches the search off). The amount of library each answer
   reads is set by `KNOWLEDGE_SEARCH_CARDS`, `_PASSAGES`, `_MAX_CHARS` and `_MAX_OFFERINGS`.
8. **Permission `knowledge.search`, open to every role.** It is one row in `permissions.py`, so
   narrowing it later is a one-line change.
9. **Measured (G5).** The eval task `knowledge_answer` has eight cases covering accuracy, grounding
   and injection. It runs through `build_library` and `write_answer`, the same functions the app
   uses. Its first report needs a real Gemini run, decided by the owner.
10. **Speaking a question (Phase 14, 2026-12-22).** A microphone in the question and follow-up boxes
    uses the browser's own speech-to-text (the Web Speech API). No model of ours is called and no
    token is spent: the words fill the box as they are recognised (after anything already typed),
    and nothing is searched until the person submits (Search in the listening bar, or the box's own
    button); then they go through the same request as typed words, so the daily limit and the one
    Gemini call are unchanged. A pause, Stop or the two-minute limit only ends listening. Chrome
    turns the speech into text at Google and Edge at Microsoft; where the browser can do it on the
    computer itself, that is asked for. Browsers without speech-to-text (Firefox) and plain-http
    pages show no microphone. Gemini audio transcription and a local Whisper model were not chosen:
    the first spends tokens on every question, the second loads the server's CPU.
    **Phase 15 (2026-12-22)** puts the same microphone on Quick Check (the company name; spoken
    words replace the box, and the old name comes back if nothing was heard) and Market Discovery
    (the description; spoken words are added after what was typed). The pieces are shared in
    `frontend/src/lib/speech/` and `components/VoiceControls.tsx`. Only the spoken part is tidied;
    typed text is never changed. Nothing is looked up or parsed until the person presses Look up or
    Parse, through the same request as typed words, so no extra model call is made.

## Consequences

- One place to learn what we sell and what we can prove. The handoff buttons carry the suggested
  market to Market Discovery and the focus area to Quick Check.
- The answer is only as good as the library. A topic with no material is shown plainly as a gap,
  which tells the team which case study to write next.
- The answer arrives in one piece after 10 to 30 seconds, with a progress line. It does not appear
  word by word: that would need a second path to the model, and its text could not be checked
  before it is shown.
- The question embedding uses whichever embedder is set up. The free local embedder (stashed work,
  ADR 0022 pending) would make that step cost nothing without any change here. Writing the answer
  with a local model is not done: a model small enough for the server's CPU is too weak for a
  cited, structured answer. It can be measured later with the same eval task.
- Revisit when Expona is chosen: the search would read from it behind the same seam
  (`find_library`). Also revisit when a web scan is wanted, which would need its own fencing,
  citations and cost decision.
