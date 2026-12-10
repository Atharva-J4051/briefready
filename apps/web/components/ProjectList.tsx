"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, isApiError } from "@/lib/api";
import { useRequireAuth } from "@/lib/hooks";
import { formatDate } from "@/lib/format";
import { languageLabel, workTypeLabel } from "@/lib/labels";
import type { Project } from "@/lib/types";
import { Badge, Button, Empty, ErrorBox, Loading } from "./ui";

export default function ProjectList() {
  const ready = useRequireAuth();
  const router = useRouter();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setError(null);
    setProjects(null);
    try {
      setProjects(await api.listProjects());
    } catch (err) {
      if (isApiError(err) && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err);
    }
  }, [router]);

  useEffect(() => {
    if (ready) void load();
  }, [ready, load]);

  if (!ready) return <Loading />;

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">Your projects</h1>
        <Link
          href="/projects/new"
          className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          New project
        </Link>
      </div>

      <ErrorBox error={error} />
      {error ? (
        <Button variant="secondary" onClick={() => void load()}>
          Try again
        </Button>
      ) : null}

      {!error && projects === null ? <Loading text="Loading your projects…" /> : null}

      {projects !== null && projects.length === 0 ? (
        <Empty>You have no projects yet. Create one to get started.</Empty>
      ) : null}

      {projects !== null && projects.length > 0 ? (
        <ul className="grid gap-3 sm:grid-cols-2">
          {projects.map((p) => (
            <li key={p.id}>
              <Link
                href={`/projects/${p.id}`}
                className="block rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-400"
              >
                <p className="font-medium text-slate-900">{p.name}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Badge tone="indigo">{workTypeLabel(p.work_type)}</Badge>
                  <Badge>{languageLabel(p.language)}</Badge>
                </div>
                <p className="mt-2 text-sm text-slate-600">
                  Deadline: {p.deadline_date ? formatDate(p.deadline_date) : "not set"}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
