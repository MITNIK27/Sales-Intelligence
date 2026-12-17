import { apiGet, apiPatch, apiPost, apiPut, apiUpload } from "@/api/client";
import type {
  BuiltInStyle,
  LearnedRule,
  Learning,
  LearningCadence,
  StyleCheck,
  StyleEdit,
  StyleProposal,
  WritingProfile,
  WritingStyleScope,
  TeamLearner,
  WritingStyles,
} from "@/api/types";

export const listWritingStyles = (scope: WritingStyleScope) =>
  apiGet<WritingStyles>(`/writing-styles?scope=${scope}`);

// The style today's emails follow when nobody has approved one. Code only, no model.
export const getBuiltInStyle = () =>
  apiGet<BuiltInStyle>("/writing-styles/built-in");

// Names, emails and phone numbers in the text, found by code before anything goes to a model.
export const checkStyleText = (description: string, exampleEmails: string[]) =>
  apiPost<StyleCheck>("/writing-styles/check", {
    description,
    example_emails: exampleEmails,
  });

// A .txt, .eml or .docx file read as plain text, to paste into an example box.
export function readStyleFile(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiUpload<{ text: string }>("/writing-styles/read-file", form);
}

// One model call (Gemini) turns what the person wrote into rules and templates. Nothing is used
// until they approve it.
export const proposeWritingStyle = (body: StyleProposal) =>
  apiPost<WritingProfile>("/writing-styles", body);

export const editWritingStyle = (id: string, changes: StyleEdit) =>
  apiPatch<WritingProfile>(`/writing-styles/${id}`, changes);

export const changeWritingStyle = (id: string, request: string) =>
  apiPost<WritingProfile>(`/writing-styles/${id}/change`, { request });

export const approveWritingStyle = (id: string) =>
  apiPost<WritingProfile>(`/writing-styles/${id}/approve`);

export const discardWritingStyle = (id: string) =>
  apiPost<WritingProfile>(`/writing-styles/${id}/discard`);

export const restoreWritingStyle = (id: string) =>
  apiPost<WritingProfile>(`/writing-styles/${id}/restore`);

// --- learning from edits (Phase 1, 4/4) ---

export const getLearning = () => apiGet<Learning>("/writing-styles/learning");

export const saveLearningSettings = (body: {
  learn_from_edits: boolean;
  cadence: LearningCadence;
  share_for_training: boolean;
}) => apiPut<Learning>("/writing-styles/learning/settings", body);

// Queues one reading of the person's edits; the worker calls the model.
export const learnNow = () => apiPost<Learning>("/writing-styles/learning/run");

export const acceptLearnedRule = (id: string) =>
  apiPost<LearnedRule>(`/writing-styles/learned-rules/${id}/accept`);

export const removeLearnedRule = (id: string) =>
  apiPost<LearnedRule>(`/writing-styles/learned-rules/${id}/remove`);

export const editLearnedRule = (id: string, text: string) =>
  apiPatch<LearnedRule>(`/writing-styles/learned-rules/${id}`, { text });

export const getTeamLearning = () =>
  apiGet<TeamLearner[]>("/writing-styles/learning/team");
