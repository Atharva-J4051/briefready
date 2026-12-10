import type {
  ChangeLabel,
  Language,
  Origin,
  Scope,
  Severity,
  WorkType,
} from "./types";

export const WORK_TYPES: { value: WorkType; label: string }[] = [
  { value: "website", label: "Website" },
  { value: "app", label: "App" },
  { value: "design", label: "Design" },
  { value: "video", label: "Video" },
  { value: "writing", label: "Writing" },
  { value: "social", label: "Social media" },
  { value: "data_entry", label: "Data entry" },
  { value: "other", label: "Other" },
];

export const LANGUAGES: { value: Language; label: string }[] = [
  { value: "en", label: "English" },
  { value: "hinglish", label: "Hinglish (Roman script)" },
];

export const SCOPES: { value: Scope; label: string }[] = [
  { value: "included", label: "Included" },
  { value: "excluded", label: "Excluded" },
  { value: "undecided", label: "Undecided" },
];

export const ORIGIN_LABEL: Record<Origin, string> = {
  client_said: "Client said",
  ai_inferred: "AI guess",
  user_added: "You added",
};

export const SEVERITY_LABEL: Record<Severity, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
};

export const CHANGE_LABEL: Record<ChangeLabel, string> = {
  in_scope: "In scope",
  new: "New ask",
  contradicts: "Contradicts the brief",
  clarification: "Clarification",
  needs_review: "Needs review",
};

export function workTypeLabel(w: WorkType): string {
  return WORK_TYPES.find((x) => x.value === w)?.label ?? w;
}

export function languageLabel(l: Language): string {
  return LANGUAGES.find((x) => x.value === l)?.label ?? l;
}
