"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { ORIGIN_LABEL, SCOPES } from "@/lib/labels";
import type { Confirmation, Requirement, RequirementPatch, Scope, Source } from "@/lib/types";
import EvidenceView from "./EvidenceView";
import { Badge, Button, ErrorBox, inputCls } from "./ui";

type Priority = "" | "must" | "should" | "could";

interface Props {
  req: Requirement;
  projectId: number;
  sources: Source[];
  reload: () => Promise<void>;
  /** Evidence inside a collapsed section (used on the Scope tab). */
  compact?: boolean;
}

const AI_BLOCK_MESSAGE =
  "This is an AI guess. Tick the approval box and write a short note before it can be Included.";

export default function RequirementCard({ req, projectId, sources, reload, compact = false }: Props) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  // edit form state
  const [text, setText] = useState(req.text);
  const [scope, setScope] = useState<Scope>(req.scope);
  const [priority, setPriority] = useState<Priority>(req.priority ?? "");
  const [confirmation, setConfirmation] = useState<Confirmation>(req.confirmation);
  const [confNote, setConfNote] = useState(req.confirmation_note ?? "");
  const [approved, setApproved] = useState(req.human_approved);
  const [approvalNote, setApprovalNote] = useState(req.approval_note ?? "");

  const isAi = req.origin === "ai_inferred";

  function openEdit(nextScope?: Scope) {
    setText(req.text);
    setScope(nextScope ?? req.scope);
    setPriority(req.priority ?? "");
    setConfirmation(req.confirmation);
    setConfNote(req.confirmation_note ?? "");
    setApproved(req.human_approved);
    setApprovalNote(req.approval_note ?? "");
    setError(null);
    setEditing(true);
  }

  async function send(patch: RequirementPatch) {
    setBusy(true);
    setError(null);
    try {
      await api.updateRequirement(projectId, req.id, patch);
      await reload();
      return true;
    } catch (err) {
      setError(err); // the API stays the enforcement point; show its message
      return false;
    } finally {
      setBusy(false);
    }
  }

  // Quick scope change from the card itself.
  async function onQuickScope(next: Scope) {
    if (next === req.scope) return;
    if (isAi && next === "included" && !req.human_approved) {
      openEdit(next);
      setError(AI_BLOCK_MESSAGE);
      return;
    }
    await send({ scope: next });
  }

  async function onSave() {
    setError(null);
    if (!text.trim()) {
      setError("The requirement text cannot be empty.");
      return;
    }
    if (isAi && approved && !approvalNote.trim()) {
      setError("Please write a short approval note explaining why you accept this AI guess.");
      return;
    }
    if (isAi && scope === "included" && !approved) {
      setError(AI_BLOCK_MESSAGE);
      return;
    }
    if (confirmation === "confirmed" && !confNote.trim()) {
      setError("Please write a short note on how this was confirmed.");
      return;
    }

    const patch: RequirementPatch = {};
    if (text.trim() !== req.text) patch.text = text.trim();
    if (scope !== req.scope) patch.scope = scope;
    if (priority !== (req.priority ?? "")) patch.priority = priority === "" ? null : priority;
    if (confirmation !== req.confirmation) patch.confirmation = confirmation;
    if (confirmation === "confirmed" && confNote.trim() !== (req.confirmation_note ?? "")) {
      patch.confirmation_note = confNote.trim();
    }
    if (isAi) {
      if (approved !== req.human_approved) patch.human_approved = approved;
      if (approved && approvalNote.trim() !== (req.approval_note ?? "")) {
        patch.approval_note = approvalNote.trim();
      }
    }
    if (Object.keys(patch).length === 0) {
      setEditing(false);
      return;
    }
    if (await send(patch)) setEditing(false);
  }

  const evidenceBlock =
    req.evidence.length === 0 ? (
      <p className="text-sm text-slate-500">No evidence quote linked to this item.</p>
    ) : (
      <div className="space-y-2">
        {req.evidence.map((ev) => (
          <EvidenceView key={ev.id} evidence={ev} sources={sources} />
        ))}
      </div>
    );

  return (
    <article className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="font-medium text-slate-900">{req.text}</p>
        <div className="flex flex-wrap gap-1">
          <Badge tone={req.origin === "client_said" ? "green" : req.origin === "ai_inferred" ? "amber" : "blue"}>
            {ORIGIN_LABEL[req.origin]}
          </Badge>
          <Badge tone={req.confirmation === "confirmed" ? "green" : "gray"}>
            {req.confirmation === "confirmed" ? "Confirmed" : "Not confirmed"}
          </Badge>
          {isAi ? (
            <Badge tone={req.human_approved ? "green" : "red"}>
              {req.human_approved ? "AI guess approved" : "Needs your approval"}
            </Badge>
          ) : null}
          {req.priority ? <Badge>{req.priority}</Badge> : null}
        </div>
      </div>

      {isAi && !req.human_approved ? (
        <p className="text-xs text-amber-800">
          The AI suggested this. It cannot be Included until you approve it.
        </p>
      ) : null}

      {compact ? (
        <details>
          <summary className="cursor-pointer text-sm text-indigo-700">Evidence ({req.evidence.length})</summary>
          <div className="mt-2">{evidenceBlock}</div>
        </details>
      ) : (
        evidenceBlock
      )}

      {!editing ? (
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor={`scope-${req.id}`} className="block text-xs font-medium text-slate-600">
              Scope
            </label>
            <select
              id={`scope-${req.id}`}
              value={req.scope}
              disabled={busy}
              onChange={(e) => void onQuickScope(e.target.value as Scope)}
              className={`${inputCls} w-40`}
            >
              {SCOPES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>
          <Button variant="secondary" onClick={() => openEdit()}>
            Edit
          </Button>
        </div>
      ) : (
        <div className="space-y-3 rounded-md border border-indigo-200 bg-indigo-50/40 p-3">
          <div>
            <label htmlFor={`text-${req.id}`} className="block text-sm font-medium">
              Requirement text
            </label>
            <textarea
              id={`text-${req.id}`}
              rows={2}
              value={text}
              onChange={(e) => setText(e.target.value)}
              className={inputCls}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor={`escope-${req.id}`} className="block text-sm font-medium">
                Scope
              </label>
              <select
                id={`escope-${req.id}`}
                value={scope}
                onChange={(e) => setScope(e.target.value as Scope)}
                className={inputCls}
              >
                {SCOPES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor={`prio-${req.id}`} className="block text-sm font-medium">
                Priority
              </label>
              <select
                id={`prio-${req.id}`}
                value={priority}
                onChange={(e) => setPriority(e.target.value as Priority)}
                className={inputCls}
              >
                <option value="">Not set</option>
                <option value="must">Must</option>
                <option value="should">Should</option>
                <option value="could">Could</option>
              </select>
            </div>
            <div>
              <label htmlFor={`conf-${req.id}`} className="block text-sm font-medium">
                Confirmation
              </label>
              <select
                id={`conf-${req.id}`}
                value={confirmation}
                onChange={(e) => setConfirmation(e.target.value as Confirmation)}
                className={inputCls}
              >
                <option value="not_confirmed">Not confirmed</option>
                <option value="confirmed">Confirmed</option>
              </select>
            </div>
          </div>

          {confirmation === "confirmed" ? (
            <div>
              <label htmlFor={`cnote-${req.id}`} className="block text-sm font-medium">
                How was it confirmed? (required)
              </label>
              <input
                id={`cnote-${req.id}`}
                value={confNote}
                onChange={(e) => setConfNote(e.target.value)}
                className={inputCls}
              />
            </div>
          ) : null}

          {isAi ? (
            <div className="space-y-2">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={approved}
                  onChange={(e) => setApproved(e.target.checked)}
                />
                I checked this AI guess and I approve it
              </label>
              {approved ? (
                <div>
                  <label htmlFor={`anote-${req.id}`} className="block text-sm font-medium">
                    Approval note (required)
                  </label>
                  <input
                    id={`anote-${req.id}`}
                    value={approvalNote}
                    onChange={(e) => setApprovalNote(e.target.value)}
                    className={inputCls}
                  />
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="flex gap-2">
            <Button onClick={() => void onSave()} loading={busy}>
              Save
            </Button>
            <Button variant="secondary" onClick={() => setEditing(false)} disabled={busy}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      <ErrorBox error={error} />
    </article>
  );
}
