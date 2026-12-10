"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "@/lib/api";
import type { DodItem, Requirement } from "@/lib/types";
import { Badge, Button, Card, Empty, ErrorBox, Field, Notice, inputCls } from "../ui";
import type { TabProps } from "./types";

export default function DodTab({ projectId, detail, reload, goTo }: TabProps) {
  const included = detail.requirements.filter((r) => r.scope === "included");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function onGenerate() {
    setBusy(true);
    setError(null);
    try {
      await api.generateDod(projectId);
      await reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (included.length === 0) {
    return (
      <Empty>
        <p>No requirement is Included yet. A Definition of Done is written for Included work.</p>
        <div className="mt-3">
          <Button variant="secondary" onClick={() => goTo("scope")}>
            Go to Scope
          </Button>
        </div>
      </Empty>
    );
  }

  return (
    <div className="space-y-4">
      <Card title="Definition of Done">
        <div className="space-y-3">
          <p className="text-sm text-slate-700">
            For each Included item, say how you and the client will both know it is finished. Every item
            must be confirmed before you can finalise.
          </p>
          <Notice>
            A <strong>suggested value</strong> is only a starting point from the AI. It is not a client
            commitment until you review it and confirm it.
          </Notice>
          <Button onClick={() => void onGenerate()} loading={busy}>
            Generate for items without one
          </Button>
          <ErrorBox error={error} />
        </div>
      </Card>

      {included.map((r) => (
        <RequirementDod key={r.id} req={r} projectId={projectId} reload={reload} />
      ))}
    </div>
  );
}

function RequirementDod({
  req,
  projectId,
  reload,
}: {
  req: Requirement;
  projectId: number;
  reload: () => Promise<void>;
}) {
  const [criterion, setCriterion] = useState("");
  const [how, setHow] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function onAdd(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!criterion.trim() || !how.trim()) {
      setError("Please fill in both the criterion and how to test it.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.addDodItem(projectId, req.id, { criterion: criterion.trim(), how_to_test: how.trim() });
      setCriterion("");
      setHow("");
      await reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <h3 className="font-medium text-slate-900">{req.text}</h3>
      <div className="mt-3 space-y-3">
        {req.dod_items.length === 0 ? (
          <p className="text-sm text-amber-800">No Definition of Done yet for this item.</p>
        ) : (
          req.dod_items.map((d) => <DodRow key={d.id} item={d} projectId={projectId} reload={reload} />)
        )}
      </div>

      <details className="mt-3">
        <summary className="cursor-pointer text-sm text-indigo-700">Add a criterion</summary>
        <form onSubmit={onAdd} className="mt-2 space-y-3" noValidate>
          <Field id={`add-c-${req.id}`} label="Done when…">
            <input
              id={`add-c-${req.id}`}
              value={criterion}
              onChange={(e) => setCriterion(e.target.value)}
              className={inputCls}
            />
          </Field>
          <Field id={`add-h-${req.id}`} label="How to test it">
            <input
              id={`add-h-${req.id}`}
              value={how}
              onChange={(e) => setHow(e.target.value)}
              className={inputCls}
            />
          </Field>
          <ErrorBox error={error} />
          <Button type="submit" loading={busy}>
            Add
          </Button>
        </form>
      </details>
    </Card>
  );
}

function DodRow({
  item,
  projectId,
  reload,
}: {
  item: DodItem;
  projectId: number;
  reload: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [criterion, setCriterion] = useState(item.criterion);
  const [how, setHow] = useState(item.how_to_test);
  const [suggested, setSuggested] = useState(item.suggested_value ?? "");
  const [needsInput, setNeedsInput] = useState(item.needs_input);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      await action();
      await reload();
      return true;
    } catch (err) {
      setError(err);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function onSave() {
    if (!criterion.trim() || !how.trim()) {
      setError("Please fill in both the criterion and how to test it.");
      return;
    }
    const ok = await run(() =>
      api.updateDodItem(projectId, item.id, {
        criterion: criterion.trim(),
        how_to_test: how.trim(),
        suggested_value: suggested.trim() === "" ? null : suggested.trim(),
        needs_input: needsInput,
      }),
    );
    if (ok) setEditing(false);
  }

  function openEdit() {
    setCriterion(item.criterion);
    setHow(item.how_to_test);
    setSuggested(item.suggested_value ?? "");
    setNeedsInput(item.needs_input);
    setError(null);
    setEditing(true);
  }

  return (
    <div className="space-y-2 rounded-md border border-slate-200 p-3">
      {!editing ? (
        <>
          <div className="flex flex-wrap gap-1">
            <Badge tone={item.confirmed ? "green" : "gray"}>{item.confirmed ? "Confirmed" : "Not confirmed"}</Badge>
            <Badge tone={item.measurable ? "green" : "amber"}>
              {item.measurable ? "Measurable" : "Not measurable yet"}
            </Badge>
            {item.needs_input ? <Badge tone="amber">Needs your input</Badge> : null}
          </div>
          <p className="text-sm">
            <span className="font-medium">Done when:</span> {item.criterion}
          </p>
          <p className="text-sm">
            <span className="font-medium">How to test:</span> {item.how_to_test}
          </p>
          {item.suggested_value ? (
            <p className="text-sm text-slate-700">
              <span className="font-medium">Suggested value (not a commitment yet):</span> {item.suggested_value}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Button
              variant={item.confirmed ? "secondary" : "primary"}
              loading={busy}
              onClick={() => void run(() => api.updateDodItem(projectId, item.id, { confirmed: !item.confirmed }))}
            >
              {item.confirmed ? "Remove confirmation" : "Confirm"}
            </Button>
            <Button variant="secondary" onClick={openEdit} disabled={busy}>
              Edit
            </Button>
            {!confirmDelete ? (
              <Button variant="secondary" onClick={() => setConfirmDelete(true)} disabled={busy}>
                Delete
              </Button>
            ) : (
              <>
                <Button
                  variant="danger"
                  loading={busy}
                  onClick={() => void run(() => api.deleteDodItem(projectId, item.id))}
                >
                  Yes, delete
                </Button>
                <Button variant="secondary" onClick={() => setConfirmDelete(false)} disabled={busy}>
                  Keep
                </Button>
              </>
            )}
          </div>
        </>
      ) : (
        <div className="space-y-3">
          <Field id={`dc-${item.id}`} label="Done when…">
            <input
              id={`dc-${item.id}`}
              value={criterion}
              onChange={(e) => setCriterion(e.target.value)}
              className={inputCls}
            />
          </Field>
          <Field id={`dh-${item.id}`} label="How to test it">
            <input id={`dh-${item.id}`} value={how} onChange={(e) => setHow(e.target.value)} className={inputCls} />
          </Field>
          <Field
            id={`ds-${item.id}`}
            label="Suggested value (optional)"
            hint="Not a client commitment until you confirm the item."
          >
            <input
              id={`ds-${item.id}`}
              value={suggested}
              onChange={(e) => setSuggested(e.target.value)}
              className={inputCls}
            />
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={needsInput} onChange={(e) => setNeedsInput(e.target.checked)} />
            This needs a number or detail from the client
          </label>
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
    </div>
  );
}
