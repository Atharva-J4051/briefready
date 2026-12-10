"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { MouseEvent } from "react";
import { useRouter } from "next/navigation";
import { api, isApiError } from "@/lib/api";
import { useRequireAuth } from "@/lib/hooks";
import { formatDate, formatDateTime } from "@/lib/format";
import { languageLabel, workTypeLabel } from "@/lib/labels";
import type { Project } from "@/lib/types";
import { Badge, Button, Empty, ErrorBox, Loading, inputCls } from "./ui";

type ListTab = "active" | "bin";

function TrashIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="M3 6h18" />
      <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" />
      <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
      <path d="M10 11v6" />
      <path d="M14 11v6" />
    </svg>
  );
}

export default function ProjectList() {
  const ready = useRequireAuth();
  const router = useRouter();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [binProjects, setBinProjects] = useState<Project[] | null>(null);
  const [activeTab, setActiveTab] = useState<ListTab>("active");
  const [search, setSearch] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [lastBinned, setLastBinned] = useState<Project | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [active, binned] = await Promise.all([api.listProjects(), api.listBinProjects()]);
      setProjects(active);
      setBinProjects(binned);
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

  async function handleMoveToBin(e: MouseEvent<HTMLButtonElement>, project: Project) {
    e.preventDefault();
    e.stopPropagation();
    setBusyId(project.id);
    setError(null);
    try {
      const moved = await api.moveToBin(project.id);
      setProjects((prev) => (prev ? prev.filter((p) => p.id !== project.id) : prev));
      setBinProjects((prev) => (prev ? [moved, ...prev.filter((p) => p.id !== project.id)] : [moved]));
      setLastBinned(moved);
    } catch (err) {
      if (isApiError(err) && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err);
    } finally {
      setBusyId(null);
    }
  }

  async function handleRestore(project: Project) {
    setBusyId(project.id);
    setError(null);
    try {
      const restored = await api.restoreProject(project.id);
      setBinProjects((prev) => (prev ? prev.filter((p) => p.id !== project.id) : prev));
      setProjects((prev) => (prev ? [restored, ...prev.filter((p) => p.id !== project.id)] : [restored]));
      if (lastBinned?.id === project.id) setLastBinned(null);
      setConfirmDeleteId(null);
    } catch (err) {
      if (isApiError(err) && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err);
    } finally {
      setBusyId(null);
    }
  }

  async function handlePermanentDelete(project: Project) {
    setBusyId(project.id);
    setError(null);
    try {
      await api.deleteProject(project.id);
      setBinProjects((prev) => (prev ? prev.filter((p) => p.id !== project.id) : prev));
      if (lastBinned?.id === project.id) setLastBinned(null);
      setConfirmDeleteId(null);
    } catch (err) {
      if (isApiError(err) && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err);
    } finally {
      setBusyId(null);
    }
  }

  const currentItems = activeTab === "active" ? projects : binProjects;

  const filteredItems = useMemo(() => {
    if (!currentItems) return null;
    const q = search.trim().toLowerCase();
    if (!q) return currentItems;
    return currentItems.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        workTypeLabel(p.work_type).toLowerCase().includes(q) ||
        languageLabel(p.language).toLowerCase().includes(q),
    );
  }, [currentItems, search]);

  if (!ready) return <Loading />;

  const activeCount = projects?.length ?? 0;
  const binCount = binProjects?.length ?? 0;

  return (
    <section className="space-y-5">
      <div className="liquid-glass glass-enter flex flex-wrap items-center justify-between gap-4 rounded-3xl p-5 sm:p-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Your projects</h1>
          <p className="mt-1 text-sm text-slate-600">
            Organize active briefs or manage dumped projects in the bin.
          </p>
        </div>
        <Link
          href="/projects/new"
          className="liquid-btn inline-flex items-center gap-1.5 rounded-full bg-gradient-to-b from-sky-500 to-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-md shadow-indigo-500/25 ring-1 ring-white/30 hover:from-sky-400 hover:to-indigo-500 hover:shadow-lg"
        >
          <span aria-hidden="true">+</span>
          New project
        </Link>
      </div>

      {/* Interactive segmented switch + live search */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div
          role="tablist"
          aria-label="Project folders"
          className="liquid-pill inline-flex w-fit items-center gap-1 rounded-full p-1"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "active"}
            onClick={() => {
              setActiveTab("active");
              setConfirmDeleteId(null);
            }}
            className={`liquid-btn inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-sm font-medium ${
              activeTab === "active"
                ? "liquid-pill-active text-slate-900"
                : "text-slate-700 hover:bg-white/30 hover:text-slate-950"
            }`}
          >
            <span>Active</span>
            <span className="rounded-full bg-slate-900/10 px-2 py-0.5 text-xs">{activeCount}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "bin"}
            onClick={() => {
              setActiveTab("bin");
              setConfirmDeleteId(null);
            }}
            className={`liquid-btn inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-sm font-medium ${
              activeTab === "bin"
                ? "liquid-pill-active text-rose-700"
                : "text-slate-700 hover:bg-white/30 hover:text-slate-950"
            }`}
          >
            <TrashIcon className="h-3.5 w-3.5" />
            <span>Bin</span>
            <span
              className={`rounded-full px-2 py-0.5 text-xs ${
                binCount > 0 ? "bg-rose-100 text-rose-800" : "bg-slate-900/10 text-slate-700"
              }`}
            >
              {binCount}
            </span>
          </button>
        </div>

        <div className="relative w-full sm:w-72">
          <input
            type="search"
            aria-label="Search projects"
            placeholder={activeTab === "active" ? "Search active projects…" : "Search bin…"}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`${inputCls} rounded-full pl-4 pr-9`}
          />
          {search ? (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => setSearch("")}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-full px-1.5 py-0.5 text-xs text-slate-500 hover:bg-slate-200/70 hover:text-slate-800"
            >
              ✕
            </button>
          ) : null}
        </div>
      </div>

      {/* Floating undo toast when a project is dumped into the bin */}
      {lastBinned ? (
        <div
          role="status"
          className="liquid-glass glass-enter flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3 text-sm text-slate-800"
        >
          <div className="flex items-center gap-2">
            <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-rose-100 text-rose-700">
              <TrashIcon className="h-3.5 w-3.5" />
            </span>
            <span>
              Dumped <strong>{lastBinned.name}</strong> into the bin.
            </span>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              loading={busyId === lastBinned.id}
              onClick={() => void handleRestore(lastBinned)}
              className="px-3 py-1 text-xs"
            >
              Undo
            </Button>
            <button
              type="button"
              aria-label="Dismiss notice"
              onClick={() => setLastBinned(null)}
              className="rounded-full px-2 py-1 text-xs text-slate-500 hover:bg-white/70 hover:text-slate-800"
            >
              ✕
            </button>
          </div>
        </div>
      ) : null}

      <ErrorBox error={error} />
      {error ? (
        <Button variant="secondary" onClick={() => void load()}>
          Try again
        </Button>
      ) : null}

      {!error && filteredItems === null ? <Loading text="Loading your projects…" /> : null}

      {filteredItems !== null && filteredItems.length === 0 ? (
        search.trim() ? (
          <Empty>No projects match &ldquo;{search.trim()}&rdquo;.</Empty>
        ) : activeTab === "active" ? (
          <Empty>You have no active projects yet. Create one to get started.</Empty>
        ) : (
          <Empty>Your bin is empty. Projects you delete will stay here until you restore or remove them.</Empty>
        )
      ) : null}

      {filteredItems !== null && filteredItems.length > 0 ? (
        activeTab === "active" ? (
          <ul className="grid gap-4 sm:grid-cols-2">
            {filteredItems.map((p) => (
              <li key={p.id} className="glass-enter">
                <div className="liquid-glass liquid-card-interactive group relative flex h-full flex-col justify-between rounded-2xl p-4">
                  <Link href={`/projects/${p.id}`} className="block flex-1 pr-10">
                    <p className="text-base font-semibold tracking-tight text-slate-900 group-hover:text-sky-700">
                      {p.name}
                    </p>
                    <div className="mt-2.5 flex flex-wrap gap-2">
                      <Badge tone="indigo">{workTypeLabel(p.work_type)}</Badge>
                      <Badge>{languageLabel(p.language)}</Badge>
                    </div>
                    <p className="mt-3 text-sm text-slate-600">
                      Deadline: {p.deadline_date ? formatDate(p.deadline_date) : "not set"}
                    </p>
                  </Link>

                  <div className="mt-3 flex items-center justify-between border-t border-white/60 pt-2.5">
                    <Link
                      href={`/projects/${p.id}`}
                      className="text-xs font-medium text-sky-700 group-hover:underline"
                    >
                      Open workspace →
                    </Link>
                    <button
                      type="button"
                      disabled={busyId === p.id}
                      onClick={(e) => void handleMoveToBin(e, p)}
                      aria-label={`Delete ${p.name} to bin`}
                      title="Move to bin"
                      className="liquid-btn inline-flex items-center gap-1.5 rounded-full border border-rose-200/75 bg-white/35 px-3 py-1 text-xs font-medium text-rose-700 backdrop-blur-md hover:border-rose-400 hover:bg-rose-500/90 hover:text-white disabled:opacity-50"
                    >
                      <TrashIcon className="h-3.5 w-3.5" />
                      <span>{busyId === p.id ? "Dumping…" : "Delete"}</span>
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <ul className="grid gap-4 sm:grid-cols-2">
            {filteredItems.map((p) => {
              const confirming = confirmDeleteId === p.id;
              return (
                <li key={p.id} className="glass-enter">
                  <div className="liquid-glass-subtle flex h-full flex-col justify-between rounded-2xl p-4">
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <Link
                          href={`/projects/${p.id}`}
                          className="text-base font-semibold tracking-tight text-slate-800 hover:text-sky-700"
                        >
                          {p.name}
                        </Link>
                        <Badge tone="red">In bin</Badge>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        <Badge tone="indigo">{workTypeLabel(p.work_type)}</Badge>
                        <Badge>{languageLabel(p.language)}</Badge>
                      </div>
                      <p className="mt-2.5 text-xs text-slate-500">
                        {p.deleted_at ? `Moved to bin: ${formatDateTime(p.deleted_at)}` : "In bin"}
                      </p>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center justify-end gap-2 border-t border-white/60 pt-3">
                      <Button
                        variant="secondary"
                        disabled={busyId === p.id}
                        onClick={() => void handleRestore(p)}
                        className="px-3 py-1 text-xs"
                      >
                        {busyId === p.id && !confirming ? "Restoring…" : "Restore"}
                      </Button>

                      {confirming ? (
                        <>
                          <Button
                            variant="danger"
                            loading={busyId === p.id}
                            onClick={() => void handlePermanentDelete(p)}
                            className="px-3 py-1 text-xs"
                          >
                            Confirm delete
                          </Button>
                          <Button
                            variant="secondary"
                            disabled={busyId === p.id}
                            onClick={() => setConfirmDeleteId(null)}
                            className="px-3 py-1 text-xs"
                          >
                            Cancel
                          </Button>
                        </>
                      ) : (
                        <button
                          type="button"
                          disabled={busyId === p.id}
                          onClick={() => setConfirmDeleteId(p.id)}
                          className="liquid-btn inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50/80 px-3 py-1 text-xs font-medium text-rose-700 hover:bg-rose-600 hover:text-white disabled:opacity-50"
                        >
                          <TrashIcon className="h-3.5 w-3.5" />
                          <span>Delete forever</span>
                        </button>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )
      ) : null}
    </section>
  );
}
