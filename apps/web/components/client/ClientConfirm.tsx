"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { ConfirmationView } from "@/lib/types";
import SnapshotView from "../SnapshotView";
import { Badge, Button, Card, Loading, Notice, inputCls } from "../ui";
import { ClientProblem, clientErrorMessage } from "./shared";

export default function ClientConfirm({ token }: { token: string }) {
  const [view, setView] = useState<ConfirmationView | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [isApprover, setIsApprover] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [doneAt, setDoneAt] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setView(await api.client.getConfirmation(token));
      setProblem(null);
    } catch (err) {
      setProblem(clientErrorMessage(err));
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  if (problem) return <ClientProblem message={problem} />;
  if (!view) return <Loading />;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const n = name.trim();
    if (!n) {
      setFormError("Please type your full name.");
      return;
    }
    if (Array.from(n).length > 100) {
      setFormError("Your name must be 100 characters or fewer.");
      return;
    }
    setBusy(true);
    setFormError(null);
    try {
      const result = await api.client.confirm(token, { name: n, is_approver: isApprover });
      setDoneAt(result.confirmed_at);
      await load();
    } catch (err) {
      setFormError(clientErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const statusBadge =
    view.status === "confirmed" ? (
      <Badge tone="green">Confirmed by the approver</Badge>
    ) : view.status === "confirmed_by_someone_else_awaiting_approver" ? (
      <Badge tone="amber">Confirmed by someone else, waiting for the approver</Badge>
    ) : (
      <Badge>Waiting for confirmation</Badge>
    );

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Please review and confirm the project brief</h1>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <span>Version {view.version_number}</span>
          {statusBadge}
        </div>
        <p className="mt-1 text-sm text-slate-600">Approver named on this brief: {view.approver_name}</p>
      </div>

      <Card>
        <SnapshotView snapshot={view.snapshot} />
        <p className="mt-4 break-all text-xs text-slate-500">
          Fingerprint (SHA-256): <span className="font-mono">{view.sha256}</span>
        </p>
      </Card>

      {doneAt ? (
        <Notice tone="success">Thank you. Your confirmation was recorded on {formatDateTime(doneAt)}.</Notice>
      ) : null}

      {view.status !== "confirmed" ? (
        <Card title="Confirm this brief">
          <form onSubmit={onSubmit} className="space-y-3" noValidate>
            <div>
              <label htmlFor="confirm_name" className="block text-sm font-medium">
                Your full name
              </label>
              <input
                id="confirm_name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={100}
                autoComplete="name"
                className={inputCls}
              />
            </div>
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={isApprover}
                onChange={(e) => setIsApprover(e.target.checked)}
                className="mt-0.5"
              />
              <span>I am {view.approver_name}, the person who approves this brief</span>
            </label>
            {formError ? (
              <p role="alert" className="text-sm text-red-700">
                {formError}
              </p>
            ) : null}
            <Button type="submit" loading={busy} className="w-full">
              Confirm
            </Button>
          </form>
        </Card>
      ) : null}

      <p className="text-xs text-slate-600">{view.disclaimer}</p>
    </div>
  );
}
