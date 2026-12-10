"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { api, isApiError } from "@/lib/api";
import { contextAround } from "@/lib/format";
import { SEVERITY_LABEL } from "@/lib/labels";
import type { Flag } from "@/lib/types";
import RequirementCard from "../RequirementCard";
import { Badge, Button, Card, Empty, ErrorBox, Field, Notice, inputCls } from "../ui";
import type { TabProps } from "./types";

export default function AnalysisTab(props: TabProps) {
  const { projectId, detail, reload, setDetail } = props;
  const sources = detail.sources.filter((s) => s.kind === "text" || s.kind === "whatsapp");
  const latest = sources.length > 0 ? sources[sources.length - 1] : null;
  const [sourceId, setSourceId] = useState<number>(latest ? latest.id : 0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [confirmReplace, setConfirmReplace] = useState(false);

  const analysed = detail.requirements.length > 0;

  async function run(replace: boolean) {
    if (!sourceId) return;
    setBusy(true);
    setError(null);
    try {
      const d = await api.analyse(projectId, replace ? { source_id: sourceId, replace: true } : { source_id: sourceId });
      setDetail(d);
      setConfirmReplace(false);
    } catch (err) {
      if (isApiError(err) && err.code === "already_analysed") {
        setConfirmReplace(true); // the API says it was analysed already: ask first
      } else {
        setError(err);
      }
    } finally {
      setBusy(false);
    }
  }

  function onRunClick() {
    if (analysed) {
      setConfirmReplace(true);
    } else {
      void run(false);
    }
  }

  const openFlags = detail.flags.filter((f) => f.status === "open");
  const resolvedFlags = detail.flags.filter((f) => f.status === "resolved");

  return (
    <div className="space-y-4">
      <Card title="Run the analysis">
        <div className="space-y-3">
          <Field id="analyse_source" label="Which client message?">
            <select
              id="analyse_source"
              value={sourceId}
              onChange={(e) => setSourceId(Number(e.target.value))}
              className={inputCls}
            >
              {sources.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.kind === "whatsapp" ? "WhatsApp chat" : "Pasted text"} #{s.id}:{" "}
                  {Array.from(s.canonical_text).slice(0, 40).join("")}…
                </option>
              ))}
            </select>
          </Field>

          {confirmReplace ? (
            <Notice tone="warning">
              <p className="font-medium">Replace the existing analysis?</p>
              <p className="mt-1">
                This deletes the current requirements, flags, questions and Definition of Done items for
                this project and runs the analysis again. Saved versions are never deleted.
              </p>
              <div className="mt-2 flex gap-2">
                <Button variant="danger" onClick={() => void run(true)} loading={busy}>
                  Yes, replace it
                </Button>
                <Button variant="secondary" onClick={() => setConfirmReplace(false)} disabled={busy}>
                  Cancel
                </Button>
              </div>
            </Notice>
          ) : (
            <Button onClick={onRunClick} loading={busy} disabled={!sourceId}>
              {analysed ? "Analyse again" : "Analyse"}
            </Button>
          )}
          {busy ? <p className="text-sm text-slate-600">The AI is reading the message. This can take a minute.</p> : null}
          <ErrorBox error={error} />
        </div>
      </Card>

      {!analysed ? (
        <Empty>No requirements yet. Run the analysis to see what the client asked for.</Empty>
      ) : (
        <>
          <section className="space-y-3">
            <h2 className="text-lg font-semibold">What the client wants</h2>
            <p className="text-sm text-slate-600">
              Green means the client said it, with a quote. Amber means the AI guessed it.
            </p>
            {detail.requirements.map((r) => (
              <RequirementCard
                key={r.id}
                req={r}
                projectId={projectId}
                sources={detail.sources}
                reload={reload}
              />
            ))}
            <AddRequirement projectId={projectId} reload={reload} />
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold">Missing or unclear</h2>
            {detail.flags.length === 0 ? (
              <Empty>No flags. Nothing missing or unclear was found.</Empty>
            ) : (
              <>
                {openFlags.map((f) => (
                  <FlagRow key={f.id} flag={f} projectId={projectId} reload={reload} sourcesText={detail.sources} />
                ))}
                {resolvedFlags.length > 0 ? (
                  <details>
                    <summary className="cursor-pointer text-sm text-indigo-700">
                      Resolved ({resolvedFlags.length})
                    </summary>
                    <div className="mt-2 space-y-3">
                      {resolvedFlags.map((f) => (
                        <FlagRow key={f.id} flag={f} projectId={projectId} reload={reload} sourcesText={detail.sources} />
                      ))}
                    </div>
                  </details>
                ) : null}
              </>
            )}
          </section>
        </>
      )}
    </div>
  );
}

function AddRequirement({ projectId, reload }: { projectId: number; reload: () => Promise<void> }) {
  const [text, setText] = useState("");
  const [priority, setPriority] = useState<"" | "must" | "should" | "could">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!text.trim()) {
      setError("Please describe the requirement.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.addRequirement(projectId, {
        text: text.trim(),
        ...(priority ? { priority } : {}),
      });
      setText("");
      setPriority("");
      await reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Add a requirement yourself">
      <form onSubmit={onSubmit} className="space-y-3" noValidate>
        <Field id="new_req" label="Requirement">
          <textarea
            id="new_req"
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className={inputCls}
          />
        </Field>
        <Field id="new_req_priority" label="Priority (optional)">
          <select
            id="new_req_priority"
            value={priority}
            onChange={(e) => setPriority(e.target.value as "" | "must" | "should" | "could")}
            className={inputCls}
          >
            <option value="">Not set</option>
            <option value="must">Must</option>
            <option value="should">Should</option>
            <option value="could">Could</option>
          </select>
        </Field>
        <ErrorBox error={error} />
        <Button type="submit" loading={busy}>
          Add requirement
        </Button>
      </form>
    </Card>
  );
}

function FlagRow({
  flag,
  projectId,
  reload,
  sourcesText,
}: {
  flag: Flag;
  projectId: number;
  reload: () => Promise<void>;
  sourcesText: { id: number; canonical_text: string }[];
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const src = flag.source_id !== null ? sourcesText.find((s) => s.id === flag.source_id) : undefined;
  const ctx = src ? contextAround(src.canonical_text, flag.start_offset, flag.end_offset, 60) : null;

  async function toggle() {
    setBusy(true);
    setError(null);
    try {
      await api.updateFlag(projectId, flag.id, {
        status: flag.status === "open" ? "resolved" : "open",
      });
      await reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const tone = flag.severity === "high" ? "red" : flag.severity === "medium" ? "amber" : "gray";

  return (
    <div className="liquid-glass-subtle space-y-2 rounded-2xl p-3.5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={tone}>{SEVERITY_LABEL[flag.severity]}</Badge>
        <Badge tone="indigo">{flag.kind}</Badge>
        <Badge>{flag.status}</Badge>
        <span className="text-xs text-slate-500">Topic: {flag.topic_id}</span>
        {flag.term ? <span className="text-xs text-slate-600">Term: &ldquo;{flag.term}&rdquo;</span> : null}
      </div>
      <p className="text-sm text-slate-800">{flag.reason}</p>
      {ctx ? (
        <p className="whitespace-pre-wrap rounded-xl border border-white/50 bg-white/35 p-2.5 text-xs text-slate-700 backdrop-blur-sm">
          {ctx.before}
          <mark className="rounded bg-yellow-200 px-0.5">{ctx.match}</mark>
          {ctx.after}
        </p>
      ) : null}
      <Button variant="secondary" onClick={() => void toggle()} loading={busy}>
        {flag.status === "open" ? "Mark resolved" : "Reopen"}
      </Button>
      <ErrorBox error={error} />
    </div>
  );
}
