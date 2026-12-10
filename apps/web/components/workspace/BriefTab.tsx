"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, isApiError } from "@/lib/api";
import { absoluteUrl, formatDateTime } from "@/lib/format";
import type { FinaliseResult, GateFailure, ProjectDetail, VersionDetail, VersionSummary } from "@/lib/types";
import CopyButton from "../CopyButton";
import SnapshotView from "../SnapshotView";
import { Badge, Button, Card, ErrorBox, Loading, Notice } from "../ui";
import type { TabId, TabProps } from "./types";

/** Confirmation state of one version, in plain words. */
function confirmationBadge(v: VersionSummary) {
  if (v.confirmations.some((c) => c.is_approver)) {
    return <Badge tone="green">Confirmed by the approver</Badge>;
  }
  if (v.confirmations.length > 0) {
    return <Badge tone="amber">Confirmed by someone else, awaiting the approver</Badge>;
  }
  return <Badge>Waiting for the client to confirm</Badge>;
}

function describeTarget(f: GateFailure, d: ProjectDetail): string {
  if (f.target_id === null) return "";
  if (f.target_type === "requirement") {
    const r = d.requirements.find((x) => x.id === f.target_id);
    return r ? `Requirement: ${r.text}` : "";
  }
  if (f.target_type === "flag") {
    const fl = d.flags.find((x) => x.id === f.target_id);
    return fl ? `Flag: ${fl.reason}` : "";
  }
  if (f.target_type === "dod") {
    for (const r of d.requirements) {
      const item = r.dod_items.find((x) => x.id === f.target_id);
      if (item) return `Definition of Done: ${item.criterion}`;
    }
  }
  return "";
}

function targetLink(f: GateFailure): { tab: TabId; label: string } {
  switch (f.target_type) {
    case "flag":
      return { tab: "analysis", label: "Open in Analysis" };
    case "dod":
      return { tab: "dod", label: "Open Definition of Done" };
    case "project":
      return { tab: "scope", label: "Edit project fields in Scope" };
    default:
      return { tab: "scope", label: "Open in Scope" };
  }
}

export default function BriefTab({ projectId, detail, reload, goTo }: TabProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  // The confirm link's token is only in this response, so it lives in state only.
  const [result, setResult] = useState<FinaliseResult | null>(null);
  const [versions, setVersions] = useState<VersionSummary[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);

  const loadVersions = useCallback(async () => {
    try {
      setVersions(await api.listVersions(projectId));
    } catch (err) {
      setError(err);
    }
  }, [projectId]);

  useEffect(() => {
    void loadVersions();
  }, [loadVersions, detail.latest_version?.id, detail.latest_version?.confirmations.length]);

  async function onFinalise() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const r = await api.finalise(projectId);
      setResult(r);
      setSelected(r.version.number);
      await reload();
      await loadVersions();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const gateFailures = isApiError(error) && error.code === "gate_failed" ? error.failures : null;
  const confirmUrl = result ? absoluteUrl(result.confirm_link.url_path) : "";

  return (
    <div className="space-y-4">
      <Card title="Finalise the brief">
        <div className="space-y-3">
          <p className="text-sm text-slate-700">
            Finalising freezes the Included work into one numbered version with a fingerprint. The client
            then confirms that exact version. A frozen version never changes. If you change anything later,
            finalising again creates a new version.
          </p>
          <Button onClick={() => void onFinalise()} loading={busy}>
            Finalise brief
          </Button>

          {gateFailures ? (
            <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-900">
              <p className="font-medium">The brief cannot be finalised yet. Please fix these:</p>
              <ul className="mt-2 space-y-2">
                {gateFailures.map((f, i) => {
                  const link = targetLink(f);
                  const what = describeTarget(f, detail);
                  return (
                    <li key={`${f.code}-${f.target_id}-${i}`} className="rounded-xl border border-white/60 bg-white/45 p-2.5 backdrop-blur-sm">
                      <p>{f.message}</p>
                      {what ? <p className="mt-1 text-xs text-slate-600">{what}</p> : null}
                      <button
                        type="button"
                        onClick={() => goTo(link.tab)}
                        className="mt-1 text-xs font-medium text-indigo-700 underline"
                      >
                        {link.label}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          ) : (
            <ErrorBox error={error} />
          )}
        </div>
      </Card>

      {result ? (
        <Card title={`Version ${result.version.number} is frozen`}>
          <div className="space-y-3">
            <p className="break-all text-xs text-slate-600">
              Fingerprint (SHA-256): <span className="font-mono">{result.version.sha256}</span>
            </p>
            {result.warnings.length > 0 ? (
              <Notice tone="warning">
                <p className="font-medium">Things to look at (these do not block finalising):</p>
                <ul className="mt-1 list-disc pl-5">
                  {result.warnings.map((w) => (
                    <li key={w.code}>{w.message}</li>
                  ))}
                </ul>
              </Notice>
            ) : null}
            <Notice tone="success">
              <p className="font-medium">Send this confirmation link to {result.snapshot.project.approver_name}</p>
              <p className="mt-1 break-all rounded-xl border border-white/60 bg-white/45 p-2.5 font-mono text-xs text-slate-900 backdrop-blur-sm">{confirmUrl}</p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <CopyButton text={confirmUrl} label="Copy link" />
                <span className="text-xs">
                  Expires {formatDateTime(result.confirm_link.expires_at)}. This link is shown only once.
                </span>
              </div>
            </Notice>
          </div>
        </Card>
      ) : null}

      <Card title="Version history">
        {versions === null ? (
          <Loading />
        ) : versions.length === 0 ? (
          <p className="text-sm text-slate-600">No version yet. Finalise the brief to create version 1.</p>
        ) : (
          <ul className="space-y-2">
            {versions.map((v) => (
              <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 p-3">
                <div className="space-y-1">
                  <p className="text-sm font-medium">
                    Version {v.number} <span className="font-normal text-slate-500">· {formatDateTime(v.created_at)}</span>
                  </p>
                  {confirmationBadge(v)}
                </div>
                <Button variant="secondary" onClick={() => setSelected(selected === v.number ? null : v.number)}>
                  {selected === v.number ? "Hide" : "View"}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {selected !== null ? <VersionViewer projectId={projectId} number={selected} /> : null}
    </div>
  );
}

function VersionViewer({ projectId, number }: { projectId: number; number: number }) {
  const [data, setData] = useState<VersionDetail | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api
      .getVersion(projectId, number)
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, number]);

  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading text="Loading the brief…" />;

  return (
    <Card title={`Brief, version ${data.version.number}`}>
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          {confirmationBadge(data.version)}
          <Link
            href={`/projects/${projectId}/brief/${data.version.number}`}
            className="text-sm font-medium text-indigo-700 underline"
          >
            Open print-friendly page
          </Link>
          <CopyButton text={data.brief_markdown} label="Copy brief text" />
        </div>
        <p className="text-xs text-slate-600">This version is frozen and read-only.</p>

        {data.version.confirmations.length > 0 ? (
          <ul className="space-y-1 text-sm">
            {data.version.confirmations.map((c) => (
              <li key={c.id}>
                {c.confirmed_by_name} confirmed on {formatDateTime(c.confirmed_at)}{" "}
                {c.is_approver ? "(as the approver)" : "(not the approver)"}
              </li>
            ))}
          </ul>
        ) : null}

        <SnapshotView snapshot={data.snapshot} />
        <p className="break-all text-xs text-slate-500">
          Fingerprint (SHA-256): <span className="font-mono">{data.version.sha256}</span>
        </p>

        <details>
          <summary className="cursor-pointer text-sm text-indigo-700">Plain text version</summary>
          <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap rounded-xl border border-white/60 bg-white/40 p-3 text-xs backdrop-blur-sm">
            {data.brief_markdown}
          </pre>
        </details>
      </div>
    </Card>
  );
}
