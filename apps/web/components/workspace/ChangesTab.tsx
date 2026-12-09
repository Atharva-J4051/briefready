"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, isApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { CHANGE_LABEL } from "@/lib/labels";
import type { ChangeLabel, ChangeRequest, RevisionsInfo } from "@/lib/types";
import CopyButton from "../CopyButton";
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Notice, inputCls } from "../ui";
import type { TabProps } from "./types";

const MAX_MESSAGE = 5000; // contract R12

const LABEL_TONE: Record<ChangeLabel, "green" | "amber" | "red" | "blue" | "gray"> = {
  in_scope: "green",
  new: "amber",
  contradicts: "red",
  clarification: "blue",
  needs_review: "gray",
};

export default function ChangesTab({ projectId, detail, reload }: TabProps) {
  const approved = detail.approved_version_number;
  const [message, setMessage] = useState("");
  const [context, setContext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [changes, setChanges] = useState<ChangeRequest[] | null>(null);
  const [checkedVersion, setCheckedVersion] = useState<number | null>(null);

  const loadChanges = useCallback(async () => {
    try {
      setChanges(await api.listChanges(projectId));
    } catch (err) {
      setError(err);
    }
  }, [projectId]);

  useEffect(() => {
    void loadChanges();
  }, [loadChanges]);

  const length = Array.from(message).length;
  const tooLong = length > MAX_MESSAGE;

  async function onCheck(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (!message.trim()) {
      setError("Please paste the client's new message first.");
      return;
    }
    if (tooLong) {
      setError(`The message is too long. The limit is ${MAX_MESSAGE.toLocaleString("en-IN")} characters.`);
      return;
    }
    setBusy(true);
    try {
      const result = await api.checkChanges(projectId, {
        message_text: message,
        ...(context.trim() ? { recent_context: context.trim() } : {}),
      });
      setCheckedVersion(result.version_number);
      setMessage("");
      await loadChanges();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      {approved === null ? (
        <Notice tone="warning">
          The client has not confirmed a version yet. Later messages can only be checked against a version
          that the approver has confirmed. Send the confirmation link first.
        </Notice>
      ) : (
        <Notice>Messages are checked against approved version {approved}.</Notice>
      )}

      <Card title="Check a new client message">
        <form onSubmit={onCheck} className="space-y-3" noValidate>
          <Field id="change_message" label="Client's new message">
            <textarea
              id="change_message"
              rows={5}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              disabled={approved === null}
              className={inputCls}
            />
          </Field>
          <p className={`text-xs ${tooLong ? "font-medium text-red-700" : "text-slate-500"}`}>
            {length.toLocaleString("en-IN")} / {MAX_MESSAGE.toLocaleString("en-IN")} characters
          </p>
          <Field id="change_context" label="Earlier messages for context (optional)">
            <textarea
              id="change_context"
              rows={2}
              value={context}
              onChange={(e) => setContext(e.target.value)}
              disabled={approved === null}
              className={inputCls}
            />
          </Field>
          <ErrorBox error={error} />
          <Button type="submit" loading={busy} disabled={approved === null || !message.trim() || tooLong}>
            Check message
          </Button>
          {checkedVersion !== null ? (
            <p className="text-xs text-slate-600">Last check was against version {checkedVersion}.</p>
          ) : null}
        </form>
      </Card>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">What the client asked for</h2>
        <p className="text-sm text-slate-600">
          Replies are drafts only. BriefReady never sends anything. Edit the draft, copy it, and send it
          yourself.
        </p>
        {changes === null ? (
          <Loading />
        ) : changes.length === 0 ? (
          <Empty>No messages checked yet.</Empty>
        ) : (
          [...changes]
            .sort((a, b) => b.id - a.id)
            .map((c) => (
              <ChangeCard
                key={c.id}
                change={c}
                projectId={projectId}
                requirementText={
                  c.matched_requirement_id !== null
                    ? (detail.requirements.find((r) => r.id === c.matched_requirement_id)?.text ?? null)
                    : null
                }
                onChanged={async () => {
                  await loadChanges();
                  await reload();
                }}
              />
            ))
        )}
      </section>

      <Revisions projectId={projectId} detail={detail} reload={reload} />
    </div>
  );
}

function ChangeCard({
  change,
  projectId,
  requirementText,
  onChanged,
}: {
  change: ChangeRequest;
  projectId: number;
  requirementText: string | null;
  onChanged: () => Promise<void>;
}) {
  const [draft, setDraft] = useState(change.reply_draft);
  const [busy, setBusy] = useState<"accept" | "dismiss" | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [accepted, setAccepted] = useState(false);

  const canAccept =
    change.status === "open" &&
    (change.label === "new" || change.label === "contradicts" || change.label === "needs_review");

  async function act(kind: "accept" | "dismiss") {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "accept") {
        await api.acceptChange(projectId, change.id);
        setAccepted(true);
      } else {
        await api.dismissChange(projectId, change.id);
      }
      await onChanged();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(null);
    }
  }

  return (
    <article className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={LABEL_TONE[change.label]}>{CHANGE_LABEL[change.label]}</Badge>
        <Badge tone={change.status === "open" ? "indigo" : "gray"}>
          {change.status === "open" ? "Open" : change.status === "accepted" ? "Accepted" : "Dismissed"}
        </Badge>
        <span className="text-xs text-slate-500">{formatDateTime(change.created_at)}</span>
      </div>

      <p className="text-sm font-medium text-slate-900">{change.ask_text}</p>

      {requirementText ? (
        <p className="text-sm text-slate-700">
          <span className="font-medium">Matches:</span> {requirementText}
        </p>
      ) : null}
      <p className="text-sm text-slate-700">
        <span className="font-medium">Why:</span> {change.reason}
      </p>
      {change.quote ? <p className="text-sm italic text-slate-600">&ldquo;{change.quote}&rdquo;</p> : null}

      <div>
        <label htmlFor={`reply-${change.id}`} className="block text-sm font-medium text-slate-800">
          Reply draft (not sent)
        </label>
        <textarea
          id={`reply-${change.id}`}
          rows={4}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          className={inputCls}
        />
        <div className="mt-2">
          <CopyButton text={draft} label="Copy reply" />
        </div>
      </div>

      {canAccept || change.status === "open" ? (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2">
            {canAccept ? (
              <Button onClick={() => void act("accept")} loading={busy === "accept"} disabled={busy !== null}>
                Accept as a new requirement
              </Button>
            ) : null}
            {change.status === "open" ? (
              <Button
                variant="secondary"
                onClick={() => void act("dismiss")}
                loading={busy === "dismiss"}
                disabled={busy !== null}
              >
                Dismiss
              </Button>
            ) : null}
          </div>
          {canAccept ? (
            <p className="text-xs text-slate-500">
              Accepting adds an Undecided requirement. It is not added to Included work until you decide.
            </p>
          ) : null}
        </div>
      ) : null}

      {accepted ? (
        <Notice tone="success">Added to Scope as an Undecided requirement.</Notice>
      ) : null}
      <ErrorBox error={error} />
    </article>
  );
}

function Revisions({
  projectId,
  detail,
  reload,
}: {
  projectId: number;
  detail: TabProps["detail"];
  reload: () => Promise<void>;
}) {
  const [info, setInfo] = useState<RevisionsInfo | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    try {
      setInfo(await api.getRevisions(projectId));
    } catch (err) {
      setError(err);
    }
  }, [projectId]);

  useEffect(() => {
    void load();
  }, [load, detail.revisions.used]);

  async function onLog(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (!note.trim()) {
      setError("Please write a short note about this round of changes.");
      return;
    }
    setBusy(true);
    try {
      await api.logRevision(projectId, note.trim());
      setNote("");
      await load();
      await reload();
    } catch (err) {
      if (isApiError(err) && err.code === "revision_limit_reached") {
        setError(
          "You have used all included revision rounds. Please create a change request for any more changes.",
        );
        await load();
      } else {
        setError(err);
      }
    } finally {
      setBusy(false);
    }
  }

  const limitReached = info !== null && info.used >= info.included;

  return (
    <Card title="Revision rounds">
      {info === null ? (
        <Loading />
      ) : (
        <div className="space-y-3">
          <p className="text-sm">
            <span className="font-medium">
              {info.used} of {info.included}
            </span>{" "}
            included rounds used.
          </p>
          {limitReached ? (
            <Notice tone="warning">
              All included revision rounds are used. Any further changes need a change request (a new
              quote or agreement).
            </Notice>
          ) : null}
          {info.rounds.length > 0 ? (
            <ol className="space-y-1 text-sm">
              {info.rounds.map((r) => (
                <li key={r.round_number}>
                  <span className="font-medium">Round {r.round_number}</span> ({formatDateTime(r.logged_at)}):{" "}
                  {r.note}
                </li>
              ))}
            </ol>
          ) : null}
          <form onSubmit={onLog} className="space-y-3" noValidate>
            <Field id="revision_note" label="Note for the next round">
              <input
                id="revision_note"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                disabled={limitReached}
                className={inputCls}
              />
            </Field>
            <Button type="submit" loading={busy} disabled={limitReached}>
              Record a revision round
            </Button>
          </form>
        </div>
      )}
      <div className="mt-3">
        <ErrorBox error={error} />
      </div>
    </Card>
  );
}
