"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "@/lib/api";
import { paiseToRupeeInput, rupeesToPaise } from "@/lib/format";
import type { PaymentTerms, Project, ProjectPatch, Scope } from "@/lib/types";
import RequirementCard from "../RequirementCard";
import { Button, Card, Empty, ErrorBox, Field, Notice, inputCls } from "../ui";
import type { TabProps } from "./types";

const GROUPS: { scope: Scope; title: string; help: string }[] = [
  { scope: "included", title: "Included", help: "Work you will do. Each item needs a Definition of Done." },
  { scope: "undecided", title: "Undecided", help: "Still to decide. These are not in the brief's promised work." },
  { scope: "excluded", title: "Excluded", help: "Work you will not do." },
];

export default function ScopeTab({ projectId, detail, reload }: TabProps) {
  return (
    <div className="space-y-6">
      <section className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold">Decide the scope</h2>
          <p className="text-sm text-slate-600">
            Scope, confirmation and origin are three separate things. Scope is your decision. Confirmation
            says the client agreed. Origin says where the item came from.
          </p>
        </div>
        {GROUPS.map((g) => {
          const items = detail.requirements.filter((r) => r.scope === g.scope);
          return (
            <div key={g.scope} className="space-y-2">
              <h3 className="font-medium">
                {g.title} ({items.length})
              </h3>
              <p className="text-xs text-slate-500">{g.help}</p>
              {items.length === 0 ? (
                <Empty>Nothing here.</Empty>
              ) : (
                items.map((r) => (
                  <RequirementCard
                    key={r.id}
                    req={r}
                    projectId={projectId}
                    sources={detail.sources}
                    reload={reload}
                    compact
                  />
                ))
              )}
            </div>
          );
        })}
      </section>

      <ProjectFields projectId={projectId} project={detail.project} reload={reload} />
    </div>
  );
}

type Fixed = "" | "true" | "false";
type Udyam = "" | "yes" | "no" | "not_sure";

/** "" -> null, whole number in range -> number, anything else -> undefined (invalid). */
function parseWhole(text: string, min: number, max: number): number | null | undefined {
  const t = text.trim();
  if (t === "") return null;
  if (!/^\d+$/.test(t)) return undefined;
  const n = parseInt(t, 10);
  return n >= min && n <= max ? n : undefined;
}

function ProjectFields({
  projectId,
  project,
  reload,
}: {
  projectId: number;
  project: Project;
  reload: () => Promise<void>;
}) {
  const pt = project.payment_terms;
  const [deadlineDate, setDeadlineDate] = useState(project.deadline_date ? project.deadline_date.slice(0, 10) : "");
  const [deadlineReason, setDeadlineReason] = useState(project.deadline_reason ?? "");
  const [fixed, setFixed] = useState<Fixed>(
    project.deadline_fixed === null ? "" : project.deadline_fixed ? "true" : "false",
  );
  const [approver, setApprover] = useState(project.approver_name ?? "");
  const [budget, setBudget] = useState(paiseToRupeeInput(project.budget_paise));
  const [advance, setAdvance] = useState(pt?.advance_percent == null ? "" : String(pt.advance_percent));
  const [acceptance, setAcceptance] = useState(
    pt?.acceptance_window_days == null ? "" : String(pt.acceptance_window_days),
  );
  const [due, setDue] = useState(pt?.payment_due_days == null ? "" : String(pt.payment_due_days));
  const [udyam, setUdyam] = useState<Udyam>(pt?.udyam_registered ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [saved, setSaved] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSaved(false);

    // Rupees are converted to integer paise here, at the API boundary.
    const budgetPaise = rupeesToPaise(budget);
    if (budgetPaise === undefined) {
      setError("Budget must be an amount in rupees, for example 25000 or 25000.50.");
      return;
    }
    const adv = parseWhole(advance, 0, 100);
    if (adv === undefined) {
      setError("Advance must be a whole number from 0 to 100.");
      return;
    }
    const acc = parseWhole(acceptance, 0, 365);
    if (acc === undefined) {
      setError("Acceptance window must be a whole number of days from 0 to 365.");
      return;
    }
    const dueDays = parseWhole(due, 0, 365);
    if (dueDays === undefined) {
      setError("Payment due days must be a whole number of days from 0 to 365.");
      return;
    }

    const allEmpty =
      adv === null && acc === null && dueDays === null && udyam === "" && (pt?.milestones.length ?? 0) === 0;
    const paymentTerms: PaymentTerms | null = allEmpty
      ? null
      : {
          advance_percent: adv,
          milestones: pt?.milestones ?? [], // milestones are cut from this build; keep any that exist
          acceptance_window_days: acc,
          payment_due_days: dueDays,
          udyam_registered: udyam === "" ? null : udyam,
        };

    const patch: ProjectPatch = {
      deadline_date: deadlineDate === "" ? null : deadlineDate,
      deadline_reason: deadlineReason.trim() === "" ? null : deadlineReason.trim(),
      deadline_fixed: fixed === "" ? null : fixed === "true",
      approver_name: approver.trim() === "" ? null : approver.trim(),
      budget_paise: budgetPaise,
      payment_terms: paymentTerms,
    };

    setBusy(true);
    try {
      await api.updateProject(projectId, patch);
      await reload();
      setSaved(true);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Deadline, budget, approver and payment terms">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <p className="text-sm text-slate-600">
          The deadline fields and the approver are needed before you can finalise the brief.
        </p>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="deadline_date" label="Deadline date">
            <input
              id="deadline_date"
              type="date"
              value={deadlineDate}
              onChange={(e) => setDeadlineDate(e.target.value)}
              className={inputCls}
            />
          </Field>
          <Field id="deadline_fixed" label="Is the deadline fixed?">
            <select
              id="deadline_fixed"
              value={fixed}
              onChange={(e) => setFixed(e.target.value as Fixed)}
              className={inputCls}
            >
              <option value="">Not set</option>
              <option value="true">Fixed, it cannot move</option>
              <option value="false">Flexible</option>
            </select>
          </Field>
        </div>
        <Field id="deadline_reason" label="Reason for the deadline" hint="For example: shop launch on Diwali.">
          <input
            id="deadline_reason"
            value={deadlineReason}
            onChange={(e) => setDeadlineReason(e.target.value)}
            className={inputCls}
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="approver_name" label="Approver name" hint="The client person who will confirm the brief.">
            <input
              id="approver_name"
              value={approver}
              onChange={(e) => setApprover(e.target.value)}
              className={inputCls}
            />
          </Field>
          <Field id="budget" label="Budget (₹)" hint="Saved as whole paise. Example: 25000 or 25000.50">
            <input
              id="budget"
              inputMode="decimal"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              className={inputCls}
            />
          </Field>
        </div>

        <fieldset className="space-y-3 rounded-md border border-slate-200 p-3">
          <legend className="px-1 text-sm font-medium">Payment terms (optional)</legend>
          <Notice>
            These are notes for your record only. They are not legal advice, they do not calculate tax or
            interest, and they do not guarantee any legal protection.
          </Notice>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field id="advance" label="Advance (%)">
              <input
                id="advance"
                inputMode="numeric"
                value={advance}
                onChange={(e) => setAdvance(e.target.value)}
                className={inputCls}
              />
            </Field>
            <Field id="acceptance" label="Acceptance window (days)">
              <input
                id="acceptance"
                inputMode="numeric"
                value={acceptance}
                onChange={(e) => setAcceptance(e.target.value)}
                className={inputCls}
              />
            </Field>
            <Field id="due" label="Payment due within (days)">
              <input
                id="due"
                inputMode="numeric"
                value={due}
                onChange={(e) => setDue(e.target.value)}
                className={inputCls}
              />
            </Field>
          </div>
          <Field id="udyam" label="Udyam registered?" hint="Recorded only. BriefReady does not check eligibility for any law.">
            <select
              id="udyam"
              value={udyam}
              onChange={(e) => setUdyam(e.target.value as Udyam)}
              className={inputCls}
            >
              <option value="">Not set</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
              <option value="not_sure">Not sure</option>
            </select>
          </Field>
        </fieldset>

        <ErrorBox error={error} />
        {saved ? <Notice tone="success">Saved.</Notice> : null}
        <Button type="submit" loading={busy}>
          Save
        </Button>
      </form>
    </Card>
  );
}
