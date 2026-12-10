// Copied from contracts/api_contract.md section 6.2. Field names are snake_case on purpose.
// Do not rename or add fields here. Change the contract first (CONTRACT pull request).

export type WorkType =
  | "website"
  | "app"
  | "design"
  | "video"
  | "writing"
  | "social"
  | "data_entry"
  | "other";
export type Language = "en" | "hinglish";
export type Scope = "included" | "excluded" | "undecided";
export type Confirmation = "confirmed" | "not_confirmed";
export type Origin = "client_said" | "ai_inferred" | "user_added";
export type MatchType = "exact" | "approximate" | "unverified";
export type Severity = "high" | "medium" | "low";
export type ChangeLabel =
  | "in_scope"
  | "new"
  | "contradicts"
  | "clarification"
  | "needs_review";

export interface I18n {
  en: string;
  hinglish: string;
}

export interface Milestone {
  label: string;
  percent: number | null;
  requirement_ids: number[];
}

export interface PaymentTerms {
  advance_percent: number | null;
  milestones: Milestone[];
  acceptance_window_days: number | null;
  payment_due_days: number | null;
  udyam_registered: "yes" | "no" | "not_sure" | null;
}

export interface Project {
  id: number;
  name: string;
  work_type: WorkType;
  language: Language;
  deadline_date: string | null;
  deadline_reason: string | null;
  deadline_fixed: boolean | null;
  budget_paise: number | null; // integer paise, never floating-point rupees
  revisions_included: number;
  approver_name: string | null;
  payment_terms: PaymentTerms | null;
  deleted_at: string | null;
  created_at: string;
}

export interface Source {
  id: number;
  project_id: number;
  kind: "text" | "whatsapp" | "change_message" | "client_answer";
  redacted_text: string;
  canonical_text: string;
  created_at: string;
}

export interface Evidence {
  id: number;
  source_id: number;
  start_offset: number | null;
  end_offset: number | null;
  quote: string;
  match_type: MatchType;
}

export interface DodItem {
  id: number;
  requirement_id: number;
  criterion: string;
  how_to_test: string;
  measurable: boolean;
  needs_input: boolean;
  suggested_value: string | null;
  confirmed: boolean;
}

export interface Requirement {
  id: number;
  project_id: number;
  text: string;
  scope: Scope;
  confirmation: Confirmation;
  confirmation_note: string | null;
  origin: Origin;
  human_approved: boolean;
  approval_note: string | null;
  priority: "must" | "should" | "could" | null;
  evidence: Evidence[];
  dod_items: DodItem[];
  created_at: string;
}

export interface Flag {
  id: number;
  project_id: number;
  requirement_id: number | null;
  source_id: number | null;
  kind: "ambiguous" | "missing" | "reference";
  topic_id: string;
  term: string | null;
  start_offset: number | null;
  end_offset: number | null;
  reason: string;
  severity: Severity;
  status: "open" | "resolved";
}

export interface Question {
  id: number;
  project_id: number;
  topic_id: string;
  topic_label: string;
  text: I18n;
  options: I18n[];
  why_it_matters: I18n;
  glossary_terms: string[];
  rank: number;
  status: "draft" | "published" | "answered" | "not_sure";
  answer_kind: "option" | "custom" | "not_sure" | null;
  answer_text: string | null;
  answered_at: string | null;
}

export interface ClientQuestion {
  id: number;
  text: I18n;
  options: I18n[];
  why_it_matters: I18n;
  glossary_terms: string[];
  status: "published" | "answered" | "not_sure";
  answer_kind: "option" | "custom" | "not_sure" | null;
  answer_text: string | null;
}

export interface ConfirmationOut {
  id: number;
  confirmed_by_name: string;
  is_approver: boolean;
  status: "confirmed" | "confirmed_by_someone_else_awaiting_approver";
  confirmed_at: string;
}

export interface VersionSummary {
  id: number;
  number: number;
  sha256: string;
  created_at: string;
  confirmations: ConfirmationOut[];
}

export interface ClientLinkSummary {
  id: number;
  kind: "questions" | "confirm";
  expires_at: string;
  revoked: boolean;
}

export interface ProjectDetail {
  project: Project;
  sources: Source[];
  requirements: Requirement[];
  flags: Flag[];
  questions: Question[];
  latest_version: VersionSummary | null;
  approved_version_number: number | null;
  revisions: { included: number; used: number };
  links: ClientLinkSummary[];
}

export interface Snapshot {
  schema_version: 1;
  project: {
    name: string;
    work_type: WorkType;
    language: Language;
    deadline: {
      date_iso: string | null;
      reason: string | null;
      fixed: boolean | null;
    };
    budget_paise: number | null;
    revisions_included: number;
    approver_name: string;
    payment_terms: PaymentTerms | null;
  };
  included: {
    requirement_id: number;
    text: string;
    origin: Origin;
    quote: string | null;
    dod: { criterion: string; how_to_test: string }[];
  }[];
  excluded: { requirement_id: number; text: string }[];
  undecided: { requirement_id: number; text: string }[];
  frozen_at: string;
}

export interface FinaliseResult {
  version: VersionSummary;
  snapshot: Snapshot;
  brief_markdown: string;
  warnings: { code: string; message: string }[];
  confirm_link: {
    id: number;
    kind: "confirm";
    token: string;
    url_path: string;
    expires_at: string;
  };
}

export interface ConfirmationView {
  version_number: number;
  sha256: string;
  approver_name: string;
  snapshot: Snapshot;
  status: "pending" | "confirmed" | "confirmed_by_someone_else_awaiting_approver";
  disclaimer: string;
}

export interface ChangeRequest {
  id: number;
  project_id: number;
  source_id: number;
  ask_text: string;
  label: ChangeLabel;
  matched_requirement_id: number | null;
  reason: string;
  quote: string | null;
  reply_draft: string;
  status: "open" | "accepted" | "dismissed";
  created_at: string;
}

// ---------------------------------------------------------------------------
// Request and response shapes written out in contract section 6.3 (endpoints).
// ---------------------------------------------------------------------------

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
}

export interface ProjectCreate {
  name: string;
  work_type: WorkType;
  language: Language;
  revisions_included?: number;
}

export interface ProjectPatch {
  name?: string;
  work_type?: WorkType;
  language?: Language;
  deadline_date?: string | null;
  deadline_reason?: string | null;
  deadline_fixed?: boolean | null;
  budget_paise?: number | null;
  revisions_included?: number;
  approver_name?: string | null;
  payment_terms?: PaymentTerms | null;
}

export interface WhatsAppReplacement {
  token: string;
  type: string;
  original: string;
}

export interface WhatsAppPreview {
  participants: string[];
  message_count: number;
  skipped_count: number;
  preview_text: string;
  replacements: WhatsAppReplacement[];
}

export interface TextSourceCreate {
  raw_text: string;
  extra_hide?: string[];
}

export interface AnalyseBody {
  source_id: number;
  replace?: boolean;
}

export interface RequirementCreate {
  text: string;
  priority?: "must" | "should" | "could";
}

export interface RequirementPatch {
  text?: string;
  scope?: Scope;
  confirmation?: Confirmation;
  confirmation_note?: string | null;
  human_approved?: boolean;
  approval_note?: string | null;
  priority?: "must" | "should" | "could" | null;
}

export interface FlagPatch {
  status: "open" | "resolved";
}

export interface QuestionsLink {
  id: number;
  kind: "questions";
  token: string;
  url_path: string;
  expires_at: string;
}

export interface PublishQuestionsResult {
  link: QuestionsLink;
  questions: Question[];
}

export interface ClientLinkInfo {
  kind: "questions" | "confirm";
  expires_at: string;
  language: Language;
}

export interface ClientQuestionsResponse {
  language: Language;
  total: number;
  answered: number;
  questions: ClientQuestion[];
}

export interface AnswerBody {
  question_id: number;
  answer_kind: "option" | "custom" | "not_sure";
  option_index?: number;
  answer_text?: string;
  lang?: Language;
}

export interface AnswerResult {
  answered: number;
  total: number;
  question_status: string;
}

export interface DodCreate {
  criterion: string;
  how_to_test: string;
}

export interface DodPatch {
  criterion?: string;
  how_to_test?: string;
  confirmed?: boolean;
  suggested_value?: string | null;
  needs_input?: boolean;
}

export interface VersionDetail {
  version: VersionSummary;
  snapshot: Snapshot;
  brief_markdown: string;
}

export interface ConfirmBody {
  name: string;
  is_approver: boolean;
}

export interface ConfirmResult {
  status: "confirmed" | "confirmed_by_someone_else_awaiting_approver";
  version_number: number;
  sha256: string;
  confirmed_at: string;
}

export interface ChangeCheckBody {
  message_text: string;
  recent_context?: string;
}

export interface ChangeCheckResult {
  source_id: number;
  version_number: number;
  asks: ChangeRequest[];
}

export interface AcceptChangeResult {
  change: ChangeRequest;
  requirement: Requirement;
}

export interface RevisionRound {
  round_number: number;
  note: string;
  logged_at: string;
}

export interface RevisionsInfo {
  included: number;
  used: number;
  rounds: RevisionRound[];
}

export interface RevisionLogged {
  round_number: number;
  used: number;
  included: number;
  remaining: number;
}

// ---------------------------------------------------------------------------
// Error shapes (contract section 6.1)
// ---------------------------------------------------------------------------

export type GateTargetType = "flag" | "requirement" | "project" | "dod";

export interface GateFailure {
  code: string;
  message: string;
  target_type: GateTargetType;
  target_id: number | null;
}

export interface DomainErrorDetail {
  code: string;
  message: string;
  failures?: GateFailure[];
}

export interface ValidationErrorItem {
  loc: (string | number)[];
  msg: string;
  type: string;
}
