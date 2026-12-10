"use client";

import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useRouter } from "next/navigation";
import { api, isApiError } from "@/lib/api";
import { useRequireAuth } from "@/lib/hooks";
import { languageLabel, workTypeLabel } from "@/lib/labels";
import type { ProjectDetail } from "@/lib/types";
import { Badge, Button, Empty, ErrorBox, Loading, Notice } from "../ui";
import type { TabId, TabProps } from "./types";
import SourceTab from "./SourceTab";
import AnalysisTab from "./AnalysisTab";
import QuestionsTab from "./QuestionsTab";
import ScopeTab from "./ScopeTab";
import DodTab from "./DodTab";
import BriefTab from "./BriefTab";
import ChangesTab from "./ChangesTab";

const TABS: { id: TabId; label: string }[] = [
  { id: "source", label: "Source" },
  { id: "analysis", label: "Analysis" },
  { id: "questions", label: "Questions" },
  { id: "scope", label: "Scope" },
  { id: "dod", label: "Definition of Done" },
  { id: "brief", label: "Final brief" },
  { id: "changes", label: "Changes" },
];

function isTabId(v: string): v is TabId {
  return TABS.some((t) => t.id === v);
}

/** Why a tab is switched off, or null when it can be opened. */
function disabledReason(tab: TabId, d: ProjectDetail): string | null {
  const hasSource = d.sources.some((s) => s.kind === "text" || s.kind === "whatsapp");
  const hasReq = d.requirements.length > 0;
  switch (tab) {
    case "analysis":
      return hasSource ? null : "Add a client message in Source first.";
    case "questions":
    case "scope":
    case "dod":
    case "brief":
      return hasReq ? null : "Run the analysis first.";
    case "changes":
      return d.latest_version ? null : "Finalise a brief first.";
    default:
      return null;
  }
}

export default function Workspace({ projectId }: { projectId: number }) {
  const ready = useRequireAuth();
  const router = useRouter();
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [confirmPurge, setConfirmPurge] = useState(false);
  const [lockedHint, setLockedHint] = useState<string | null>(null);
  const [tab, setTab] = useState<TabId>("source");

  const validId = Number.isInteger(projectId) && projectId > 0;

  const handleError = useCallback(
    (err: unknown): boolean => {
      if (isApiError(err) && err.status === 401) {
        router.replace("/login");
        return true;
      }
      return false;
    },
    [router],
  );

  const load = useCallback(async () => {
    try {
      const d = await api.getProject(projectId);
      setDetail(d);
      setError(null);
    } catch (err) {
      if (!handleError(err)) setError(err);
    }
  }, [projectId, handleError]);

  // Silent refresh used by the tabs after every change.
  const reload = useCallback(async () => {
    await load();
  }, [load]);

  useEffect(() => {
    if (ready && validId) void load();
  }, [ready, validId, load]);

  // Remember the open tab in the address (#analysis) so a refresh keeps it.
  useEffect(() => {
    const fromHash = window.location.hash.replace("#", "");
    if (isTabId(fromHash)) setTab(fromHash);
  }, []);

  const goTo = useCallback((next: TabId) => {
    setLockedHint(null);
    setTab(next);
    window.history.replaceState(null, "", `#${next}`);
    window.scrollTo({ top: 0 });
  }, []);

  async function moveToBin() {
    setActionBusy(true);
    try {
      await api.moveToBin(projectId);
      router.push("/");
    } catch (err) {
      if (!handleError(err)) setError(err);
      setActionBusy(false);
    }
  }

  async function restoreFromBin() {
    setActionBusy(true);
    try {
      await api.restoreProject(projectId);
      setConfirmPurge(false);
      await load();
    } catch (err) {
      if (!handleError(err)) setError(err);
    } finally {
      setActionBusy(false);
    }
  }

  async function deleteForever() {
    setActionBusy(true);
    try {
      await api.deleteProject(projectId);
      router.push("/");
    } catch (err) {
      if (!handleError(err)) setError(err);
      setActionBusy(false);
    }
  }

  if (!validId) return <Empty>We could not find that project.</Empty>;
  if (!ready) return <Loading />;

  if (error) {
    const notFound = isApiError(error) && error.status === 404;
    return (
      <div className="space-y-3">
        {notFound ? <Empty>We could not find that project.</Empty> : <ErrorBox error={error} />}
        {!notFound ? (
          <Button variant="secondary" onClick={() => void load()}>
            Try again
          </Button>
        ) : null}
      </div>
    );
  }

  if (!detail) return <Loading text="Loading project…" />;

  const p = detail.project;
  const reason = disabledReason(tab, detail);
  const props: TabProps = { projectId, detail, reload, setDetail, goTo };

  let body: ReactNode;
  if (reason) {
    body = <Empty>{reason}</Empty>;
  } else if (tab === "source") {
    body = <SourceTab {...props} />;
  } else if (tab === "analysis") {
    body = <AnalysisTab {...props} />;
  } else if (tab === "questions") {
    body = <QuestionsTab {...props} />;
  } else if (tab === "scope") {
    body = <ScopeTab {...props} />;
  } else if (tab === "dod") {
    body = <DodTab {...props} />;
  } else if (tab === "brief") {
    body = <BriefTab {...props} />;
  } else {
    body = <ChangesTab {...props} />;
  }

  return (
    <div className="space-y-5">
      {p.deleted_at ? (
        <Notice tone="warning">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>This project is currently in the bin. Restore it to resume work, or delete it forever.</span>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" loading={actionBusy} onClick={() => void restoreFromBin()} className="px-3 py-1 text-xs">
                Restore
              </Button>
              {confirmPurge ? (
                <>
                  <Button variant="danger" loading={actionBusy} onClick={() => void deleteForever()} className="px-3 py-1 text-xs">
                    Confirm delete
                  </Button>
                  <Button variant="secondary" disabled={actionBusy} onClick={() => setConfirmPurge(false)} className="px-3 py-1 text-xs">
                    Cancel
                  </Button>
                </>
              ) : (
                <Button variant="danger" disabled={actionBusy} onClick={() => setConfirmPurge(true)} className="px-3 py-1 text-xs">
                  Delete forever
                </Button>
              )}
            </div>
          </div>
        </Notice>
      ) : null}

      <div className="liquid-glass glass-enter flex flex-wrap items-start justify-between gap-4 rounded-3xl p-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{p.name}</h1>
          <div className="mt-2.5 flex flex-wrap gap-2">
            <Badge tone="indigo">{workTypeLabel(p.work_type)}</Badge>
            <Badge>{languageLabel(p.language)}</Badge>
            {p.deleted_at ? <Badge tone="red">In bin</Badge> : null}
            {detail.approved_version_number !== null ? (
              <Badge tone="green">Approved version {detail.approved_version_number}</Badge>
            ) : detail.latest_version ? (
              <Badge tone="amber">Version {detail.latest_version.number} awaiting approval</Badge>
            ) : (
              <Badge>No version yet</Badge>
            )}
          </div>
        </div>
        {!p.deleted_at ? (
          <Button
            variant="secondary"
            loading={actionBusy}
            onClick={() => void moveToBin()}
            className="border-rose-200/80 text-rose-700 hover:bg-rose-500 hover:text-white"
          >
            Move to bin
          </Button>
        ) : null}
      </div>

      <div
        role="tablist"
        aria-label="Project sections"
        className="liquid-pill flex gap-1 overflow-x-auto rounded-2xl p-1.5"
      >
        {TABS.map((t) => {
          const off = disabledReason(t.id, detail);
          const active = t.id === tab;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              aria-disabled={off !== null}
              title={off ?? undefined}
              onClick={() => {
                if (off === null) {
                  goTo(t.id);
                } else {
                  setLockedHint(off);
                }
              }}
              className={`liquid-btn whitespace-nowrap rounded-xl px-3.5 py-2 text-sm font-medium ${
                active
                  ? "liquid-pill-active text-slate-900"
                  : off
                    ? "cursor-not-allowed text-slate-500/70 hover:bg-white/20"
                    : "text-slate-700 hover:bg-white/40 hover:text-slate-950"
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </div>

      {lockedHint ? <Notice tone="info">{lockedHint}</Notice> : null}

      <div role="tabpanel">{body}</div>
    </div>
  );
}
