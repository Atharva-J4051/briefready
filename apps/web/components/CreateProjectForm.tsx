"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";
import { api, isApiError } from "@/lib/api";
import { useRequireAuth } from "@/lib/hooks";
import { LANGUAGES, WORK_TYPES } from "@/lib/labels";
import type { Language, WorkType } from "@/lib/types";
import { Button, Card, ErrorBox, Field, Loading, inputCls } from "./ui";

export default function CreateProjectForm() {
  const ready = useRequireAuth();
  const router = useRouter();
  const [name, setName] = useState("");
  const [workType, setWorkType] = useState<WorkType>("website");
  const [language, setLanguage] = useState<Language>("en");
  const [revisions, setRevisions] = useState("2");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  if (!ready) return <Loading />;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    const rev = Number(revisions);
    if (!name.trim()) {
      setError("Please enter a project name.");
      return;
    }
    if (!Number.isInteger(rev) || rev < 0 || rev > 20) {
      setError("Revisions included must be a whole number from 0 to 20.");
      return;
    }
    setBusy(true);
    try {
      const project = await api.createProject({
        name: name.trim(),
        work_type: workType,
        language,
        revisions_included: rev,
      });
      router.push(`/projects/${project.id}`);
    } catch (err) {
      if (isApiError(err) && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err);
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-lg">
      <Card title="New project">
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Field id="name" label="Project name" hint="For example: Cafe website for Meera">
            <input
              id="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={200}
              className={inputCls}
            />
          </Field>
          <Field id="work_type" label="Type of work">
            <select
              id="work_type"
              value={workType}
              onChange={(e) => setWorkType(e.target.value as WorkType)}
              className={inputCls}
            >
              {WORK_TYPES.map((w) => (
                <option key={w.value} value={w.value}>
                  {w.label}
                </option>
              ))}
            </select>
          </Field>
          <Field
            id="language"
            label="Client language"
            hint="The client questions page uses this language."
          >
            <select
              id="language"
              value={language}
              onChange={(e) => setLanguage(e.target.value as Language)}
              className={inputCls}
            >
              {LANGUAGES.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label}
                </option>
              ))}
            </select>
          </Field>
          <Field
            id="revisions"
            label="Revision rounds included"
            hint="How many rounds of changes the price covers."
          >
            <input
              id="revisions"
              type="number"
              inputMode="numeric"
              min={0}
              max={20}
              value={revisions}
              onChange={(e) => setRevisions(e.target.value)}
              className={inputCls}
            />
          </Field>
          <ErrorBox error={error} />
          <Button type="submit" loading={busy} className="w-full">
            Create project
          </Button>
        </form>
      </Card>
    </div>
  );
}
