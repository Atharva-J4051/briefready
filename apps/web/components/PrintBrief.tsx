"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, isApiError } from "@/lib/api";
import { useRequireAuth } from "@/lib/hooks";
import { formatDateTime } from "@/lib/format";
import type { VersionDetail } from "@/lib/types";
import SnapshotView from "./SnapshotView";
import { Button, Empty, ErrorBox, Loading } from "./ui";

export default function PrintBrief({ projectId, number }: { projectId: number; number: number }) {
  const ready = useRequireAuth();
  const router = useRouter();
  const [data, setData] = useState<VersionDetail | null>(null);
  const [error, setError] = useState<unknown>(null);

  const valid = Number.isInteger(projectId) && projectId > 0 && Number.isInteger(number) && number > 0;

  useEffect(() => {
    if (!ready || !valid) return;
    let cancelled = false;
    api
      .getVersion(projectId, number)
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (isApiError(err) && err.status === 401) {
          router.replace("/login");
          return;
        }
        setError(err);
      });
    return () => {
      cancelled = true;
    };
  }, [ready, valid, projectId, number, router]);

  if (!valid) return <Empty>We could not find that brief.</Empty>;
  if (!ready) return <Loading />;
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading text="Loading the brief…" />;

  const approved = data.version.confirmations.find((c) => c.is_approver);

  return (
    <article className="mx-auto max-w-3xl space-y-4 bg-white p-4 print:p-0">
      <div className="flex flex-wrap items-center gap-2 print:hidden">
        <Button onClick={() => window.print()}>Print or save as PDF</Button>
        <Link href={`/projects/${projectId}#brief`} className="text-sm text-indigo-700 underline">
          Back to the project
        </Link>
      </div>

      <header>
        <h1 className="text-2xl font-semibold">Project brief, version {data.version.number}</h1>
        <p className="text-sm text-slate-600">Created {formatDateTime(data.version.created_at)}</p>
        <p className="mt-1 text-sm">
          {approved
            ? `Confirmed by ${approved.confirmed_by_name} (approver) on ${formatDateTime(approved.confirmed_at)}.`
            : "Not yet confirmed by the approver."}
        </p>
      </header>

      <SnapshotView snapshot={data.snapshot} />

      <p className="break-all text-xs text-slate-500">
        Fingerprint (SHA-256): <span className="font-mono">{data.version.sha256}</span>
      </p>
      <p className="text-xs text-slate-600">
        This is a dated record of what both sides agreed. It is not a legal e-signature, and it does not
        calculate tax or interest.
      </p>
    </article>
  );
}
