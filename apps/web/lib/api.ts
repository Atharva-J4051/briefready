// The ONLY module that calls the backend. Every screen imports from here.
// Routes, bodies and response shapes follow contracts/api_contract.md exactly.

import type {
  AcceptChangeResult,
  AnalyseBody,
  AnswerBody,
  AnswerResult,
  ChangeCheckBody,
  ChangeCheckResult,
  ChangeRequest,
  ClientLinkInfo,
  ClientQuestionsResponse,
  ConfirmBody,
  ConfirmationView,
  ConfirmResult,
  DodCreate,
  DodItem,
  DodPatch,
  DomainErrorDetail,
  FinaliseResult,
  Flag,
  FlagPatch,
  GateFailure,
  LoginResponse,
  Project,
  ProjectCreate,
  ProjectDetail,
  ProjectPatch,
  PublishQuestionsResult,
  Requirement,
  RequirementCreate,
  RequirementPatch,
  RevisionLogged,
  RevisionsInfo,
  Source,
  TextSourceCreate,
  ValidationErrorItem,
  VersionDetail,
  VersionSummary,
  WhatsAppPreview,
} from "./types";

export const API_URL: string = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

// ---------------------------------------------------------------------------
// Token storage: sessionStorage, so it disappears when the tab closes.
// The token is never logged and never put in a URL.
// ---------------------------------------------------------------------------

const TOKEN_KEY = "briefready_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(TOKEN_KEY, token);
  } catch {
    // Storage blocked (private mode). The user will have to log in again.
  }
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // Nothing to clear.
  }
}

export function isLoggedIn(): boolean {
  return getToken() !== null;
}

// ---------------------------------------------------------------------------
// Typed errors. Handles both {detail:{code,message}} and FastAPI's
// {detail:[{loc,msg,type}]} so screens can show one plain message.
// ---------------------------------------------------------------------------

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly failures: GateFailure[];
  readonly validation: ValidationErrorItem[];

  constructor(
    status: number,
    code: string,
    message: string,
    failures: GateFailure[] = [],
    validation: ValidationErrorItem[] = [],
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.failures = failures;
    this.validation = validation;
  }
}

export function isApiError(e: unknown): e is ApiError {
  return e instanceof ApiError;
}

/** A safe, plain message for any thrown value. Never a stack trace. */
export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  return "Something went wrong. Please try again.";
}

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function isGateFailure(v: unknown): v is GateFailure {
  return (
    isRecord(v) &&
    typeof v.code === "string" &&
    typeof v.message === "string" &&
    typeof v.target_type === "string"
  );
}

function isValidationItem(v: unknown): v is ValidationErrorItem {
  return isRecord(v) && typeof v.msg === "string" && Array.isArray(v.loc);
}

function fallbackMessage(status: number): string {
  if (status === 401) return "Please log in again.";
  if (status === 404) return "We could not find that.";
  if (status === 413) return "That is too large. Please send something smaller.";
  if (status === 429) return "Too many requests. Please wait a moment and try again.";
  if (status >= 500) return "The server had a problem. Please try again.";
  return "Something went wrong. Please try again.";
}

function toApiError(status: number, body: unknown): ApiError {
  const detail = isRecord(body) ? body.detail : undefined;

  if (Array.isArray(detail)) {
    const items = detail.filter(isValidationItem);
    const first = items[0];
    const field = first ? String(first.loc[first.loc.length - 1]) : "";
    const message = first
      ? `Please check the form. ${field ? field + ": " : ""}${first.msg}`
      : "Please check the form and try again.";
    return new ApiError(status, "validation_error", message, [], items);
  }

  if (isRecord(detail) && typeof detail.code === "string") {
    const d = detail as unknown as DomainErrorDetail;
    const failures = Array.isArray(d.failures) ? d.failures.filter(isGateFailure) : [];
    const message =
      typeof d.message === "string" && d.message ? d.message : fallbackMessage(status);
    return new ApiError(status, d.code, message, failures);
  }

  return new ApiError(status, "http_" + status, fallbackMessage(status));
}

// ---------------------------------------------------------------------------
// Core request helper
// ---------------------------------------------------------------------------

type Method = "GET" | "POST" | "PATCH" | "DELETE";

interface RequestOptions {
  json?: unknown;
  form?: FormData;
  /** true = freelancer route, needs the Bearer token. false = /c/{token} client route. */
  auth: boolean;
}

async function readJson(res: Response): Promise<unknown> {
  const text = await res.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

async function request<T>(method: Method, path: string, opts: RequestOptions): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };

  if (opts.auth) {
    const token = getToken();
    if (!token) throw new ApiError(401, "unauthorized", "Please log in to continue.");
    headers.Authorization = `Bearer ${token}`;
  }

  let body: BodyInit | undefined;
  if (opts.form) {
    body = opts.form; // the browser sets the multipart Content-Type itself
  } else if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  }

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { method, headers, body, cache: "no-store" });
  } catch {
    throw new ApiError(
      0,
      "network_error",
      "Cannot reach the server. Check your internet connection and that the API is running.",
    );
  }

  if (res.status === 204) return undefined as T;

  const data = await readJson(res);

  if (!res.ok) {
    if (res.status === 401 && opts.auth) clearToken();
    throw toApiError(res.status, data);
  }

  if (data === null) {
    throw new ApiError(res.status, "bad_response", "The server sent an unexpected reply.");
  }
  return data as T;
}

function get<T>(path: string, auth = true): Promise<T> {
  return request<T>("GET", path, { auth });
}
function post<T>(path: string, json?: unknown, auth = true): Promise<T> {
  return request<T>("POST", path, { json, auth });
}
function patch<T>(path: string, json: unknown): Promise<T> {
  return request<T>("PATCH", path, { json, auth: true });
}
function del(path: string): Promise<void> {
  return request<void>("DELETE", path, { auth: true });
}

function enc(token: string): string {
  return encodeURIComponent(token);
}

// ---------------------------------------------------------------------------
// Endpoints (contract section 6.3), grouped as the contract groups them
// ---------------------------------------------------------------------------

export const api = {
  health: () => get<{ status: "ok" }>("/health", false),

  // Auth
  async login(email: string, password: string): Promise<LoginResponse> {
    const res = await post<LoginResponse>("/auth/login", { email, password }, false);
    setToken(res.access_token);
    return res;
  },
  logout: (): void => clearToken(),

  // Projects
  createProject: (body: ProjectCreate) => post<Project>("/projects", body),
  listProjects: () => get<Project[]>("/projects"),
  listBinProjects: () => get<Project[]>("/projects/bin"),
  getProject: (id: number) => get<ProjectDetail>(`/projects/${id}`),
  updateProject: (id: number, body: ProjectPatch) => patch<Project>(`/projects/${id}`, body),
  moveToBin: (id: number) => post<Project>(`/projects/${id}/bin`),
  restoreProject: (id: number) => post<Project>(`/projects/${id}/restore`),
  deleteProject: (id: number) => del(`/projects/${id}`),

  // Inputs and sources
  previewWhatsApp(file: File, clientSender?: string, extraHide?: string[]): Promise<WhatsAppPreview> {
    const form = new FormData();
    form.append("file", file);
    if (clientSender) form.append("client_sender", clientSender);
    if (extraHide && extraHide.length > 0) form.append("extra_hide", JSON.stringify(extraHide));
    return request<WhatsAppPreview>("POST", "/inputs/whatsapp/preview", { form, auth: true });
  },
  addWhatsAppSource(
    projectId: number,
    file: File,
    clientSender: string,
    extraHide?: string[],
  ): Promise<Source> {
    const form = new FormData();
    form.append("file", file);
    form.append("client_sender", clientSender);
    if (extraHide && extraHide.length > 0) form.append("extra_hide", JSON.stringify(extraHide));
    return request<Source>("POST", `/projects/${projectId}/sources/whatsapp`, { form, auth: true });
  },
  addTextSource: (projectId: number, body: TextSourceCreate) =>
    post<Source>(`/projects/${projectId}/sources/text`, body),

  // Analysis
  analyse: (projectId: number, body: AnalyseBody) =>
    post<ProjectDetail>(`/projects/${projectId}/analyse`, body),

  // Requirements and flags
  addRequirement: (projectId: number, body: RequirementCreate) =>
    post<Requirement>(`/projects/${projectId}/requirements`, body),
  updateRequirement: (projectId: number, rid: number, body: RequirementPatch) =>
    patch<Requirement>(`/projects/${projectId}/requirements/${rid}`, body),
  updateFlag: (projectId: number, fid: number, body: FlagPatch) =>
    patch<Flag>(`/projects/${projectId}/flags/${fid}`, body),

  // Questions and links (freelancer side)
  publishQuestions: (projectId: number) =>
    post<PublishQuestionsResult>(`/projects/${projectId}/questions/publish`),
  revokeLink: (projectId: number, linkId: number) =>
    request<void>("POST", `/projects/${projectId}/links/${linkId}/revoke`, { auth: true }),

  // Definition of Done
  generateDod: (projectId: number) => post<DodItem[]>(`/projects/${projectId}/dod/generate`),
  addDodItem: (projectId: number, rid: number, body: DodCreate) =>
    post<DodItem>(`/projects/${projectId}/requirements/${rid}/dod`, body),
  updateDodItem: (projectId: number, did: number, body: DodPatch) =>
    patch<DodItem>(`/projects/${projectId}/dod/${did}`, body),
  deleteDodItem: (projectId: number, did: number) => del(`/projects/${projectId}/dod/${did}`),

  // Finalise and versions
  finalise: (projectId: number) => post<FinaliseResult>(`/projects/${projectId}/finalise`),
  listVersions: (projectId: number) => get<VersionSummary[]>(`/projects/${projectId}/versions`),
  getVersion: (projectId: number, number: number) =>
    get<VersionDetail>(`/projects/${projectId}/versions/${number}`),

  // Changes and revisions
  checkChanges: (projectId: number, body: ChangeCheckBody) =>
    post<ChangeCheckResult>(`/projects/${projectId}/changes/check`, body),
  listChanges: (projectId: number) => get<ChangeRequest[]>(`/projects/${projectId}/changes`),
  acceptChange: (projectId: number, cid: number) =>
    post<AcceptChangeResult>(`/projects/${projectId}/changes/${cid}/accept`),
  dismissChange: (projectId: number, cid: number) =>
    post<ChangeRequest>(`/projects/${projectId}/changes/${cid}/dismiss`),
  logRevision: (projectId: number, note: string) =>
    post<RevisionLogged>(`/projects/${projectId}/revisions`, { note }),
  getRevisions: (projectId: number) => get<RevisionsInfo>(`/projects/${projectId}/revisions`),

  // Client routes: NO Authorization header
  client: {
    getLink: (token: string) => get<ClientLinkInfo>(`/c/${enc(token)}`, false),
    getQuestions: (token: string) =>
      get<ClientQuestionsResponse>(`/c/${enc(token)}/questions`, false),
    answer: (token: string, body: AnswerBody) =>
      post<AnswerResult>(`/c/${enc(token)}/answers`, body, false),
    getConfirmation: (token: string) =>
      get<ConfirmationView>(`/c/${enc(token)}/confirmation`, false),
    confirm: (token: string, body: ConfirmBody) =>
      post<ConfirmResult>(`/c/${enc(token)}/confirm`, body, false),
  },
};
