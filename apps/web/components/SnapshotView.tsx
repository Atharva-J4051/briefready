import { formatDate, formatDateTime, formatPaise } from "@/lib/format";
import { workTypeLabel } from "@/lib/labels";
import type { Snapshot } from "@/lib/types";

// Read-only view of a frozen brief. Used on the client confirmation page, the
// version viewer and the print page. Money is shown in INR from integer paise.
export default function SnapshotView({ snapshot }: { snapshot: Snapshot }) {
  const p = snapshot.project;
  const pt = p.payment_terms;

  return (
    <div className="space-y-5 text-sm text-slate-900">
      <section>
        <h2 className="text-lg font-semibold">{p.name}</h2>
        <dl className="mt-2 grid gap-x-6 gap-y-1 sm:grid-cols-2">
          <Row label="Type of work" value={workTypeLabel(p.work_type)} />
          <Row label="Approver" value={p.approver_name} />
          <Row
            label="Deadline"
            value={
              p.deadline.date_iso
                ? `${formatDate(p.deadline.date_iso)}${p.deadline.fixed === null ? "" : p.deadline.fixed ? " (fixed)" : " (flexible)"}`
                : "Not set"
            }
          />
          <Row label="Deadline reason" value={p.deadline.reason ?? "Not set"} />
          <Row label="Budget" value={formatPaise(p.budget_paise)} />
          <Row label="Revision rounds included" value={String(p.revisions_included)} />
        </dl>
      </section>

      <section>
        <h3 className="font-semibold">Included work</h3>
        {snapshot.included.length === 0 ? (
          <p className="mt-1 text-slate-600">Nothing included.</p>
        ) : (
          <ol className="mt-2 space-y-3">
            {snapshot.included.map((r) => (
              <li key={r.requirement_id} className="rounded-md border border-slate-200 p-3">
                <p className="font-medium">{r.text}</p>
                {r.quote ? (
                  <p className="mt-1 italic text-slate-600">Client&apos;s words: &ldquo;{r.quote}&rdquo;</p>
                ) : null}
                {r.dod.length > 0 ? (
                  <ul className="mt-2 list-disc space-y-1 pl-5">
                    {r.dod.map((d, i) => (
                      <li key={i}>
                        <span className="font-medium">Done when:</span> {d.criterion}{" "}
                        <span className="text-slate-600">How to check: {d.how_to_test}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </section>

      <section>
        <h3 className="font-semibold">Not included</h3>
        {snapshot.excluded.length === 0 ? (
          <p className="mt-1 text-slate-600">Nothing listed.</p>
        ) : (
          <ul className="mt-1 list-disc pl-5">
            {snapshot.excluded.map((r) => (
              <li key={r.requirement_id}>{r.text}</li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h3 className="font-semibold">Not decided yet</h3>
        {snapshot.undecided.length === 0 ? (
          <p className="mt-1 text-slate-600">Nothing listed.</p>
        ) : (
          <ul className="mt-1 list-disc pl-5">
            {snapshot.undecided.map((r) => (
              <li key={r.requirement_id}>{r.text}</li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h3 className="font-semibold">Payment terms (for the record)</h3>
        {pt === null ? (
          <p className="mt-1 text-slate-600">None recorded.</p>
        ) : (
          <dl className="mt-1 grid gap-x-6 gap-y-1 sm:grid-cols-2">
            <Row label="Advance" value={pt.advance_percent === null ? "Not set" : `${pt.advance_percent}%`} />
            <Row
              label="Acceptance window"
              value={pt.acceptance_window_days === null ? "Not set" : `${pt.acceptance_window_days} days`}
            />
            <Row
              label="Payment due within"
              value={pt.payment_due_days === null ? "Not set" : `${pt.payment_due_days} days`}
            />
          </dl>
        )}
      </section>

      <p className="text-xs text-slate-500">Frozen on {formatDateTime(snapshot.frozen_at)}</p>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex gap-2">
      <dt className="text-slate-600">{label}:</dt>
      <dd className="font-medium">{value}</dd>
    </div>
  );
}
