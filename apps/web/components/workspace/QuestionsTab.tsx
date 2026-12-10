"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { absoluteUrl, formatDateTime } from "@/lib/format";
import type { PublishQuestionsResult } from "@/lib/types";
import CopyButton from "../CopyButton";
import { Badge, Button, Card, Empty, ErrorBox, Notice } from "../ui";
import type { TabProps } from "./types";

const STATUS_LABEL = {
  draft: "Draft",
  published: "Sent to client",
  answered: "Answered",
  not_sure: "Client was not sure",
} as const;

export default function QuestionsTab({ projectId, detail, reload }: TabProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  // The raw token is shown only in the publish response, so we keep it in state only.
  const [published, setPublished] = useState<PublishQuestionsResult | null>(null);
  const [revokeBusy, setRevokeBusy] = useState<number | null>(null);

  const lang = detail.project.language;
  const questions = [...detail.questions].sort((a, b) => a.rank - b.rank);
  const answered = questions.filter((q) => q.status === "answered" || q.status === "not_sure").length;
  const questionLinks = detail.links.filter((l) => l.kind === "questions");

  async function onPublish() {
    setBusy(true);
    setError(null);
    try {
      const result = await api.publishQuestions(projectId);
      setPublished(result);
      await reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function onRevoke(linkId: number) {
    setRevokeBusy(linkId);
    setError(null);
    try {
      await api.revokeLink(projectId, linkId);
      await reload();
    } catch (err) {
      setError(err);
    } finally {
      setRevokeBusy(null);
    }
  }

  const fullUrl = published ? absoluteUrl(published.link.url_path) : "";

  return (
    <div className="space-y-4">
      <Card title="Questions for the client">
        {questions.length === 0 ? (
          <Empty>No questions yet. Run the analysis, which prepares questions about what is missing.</Empty>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-slate-600">
              {answered} of {questions.length} answered. The client sees these in{" "}
              {lang === "en" ? "English" : "Hinglish"}.
            </p>
            <ol className="space-y-3">
              {questions.map((q) => (
                <li key={q.id} className="rounded-md border border-slate-200 p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs text-slate-500">#{q.rank}</span>
                    <Badge tone="indigo">{q.topic_label}</Badge>
                    <Badge tone={q.status === "answered" ? "green" : q.status === "not_sure" ? "amber" : "gray"}>
                      {STATUS_LABEL[q.status]}
                    </Badge>
                  </div>
                  <p className="mt-2 text-sm font-medium text-slate-900">{q.text[lang]}</p>
                  {q.options.length > 0 ? (
                    <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">
                      {q.options.map((o, i) => (
                        <li key={i}>{o[lang]}</li>
                      ))}
                    </ul>
                  ) : null}
                  <p className="mt-1 text-xs text-slate-500">Why it matters: {q.why_it_matters[lang]}</p>
                  {q.answer_kind ? (
                    <p className="mt-1 text-sm text-slate-800">
                      Answer: {q.answer_kind === "not_sure" ? "Not sure" : (q.answer_text ?? "")}
                    </p>
                  ) : null}
                </li>
              ))}
            </ol>
            <Button onClick={() => void onPublish()} loading={busy}>
              {questionLinks.length > 0 ? "Publish again (new link)" : "Publish and get link"}
            </Button>
          </div>
        )}
        <div className="mt-3">
          <ErrorBox error={error} />
        </div>
      </Card>

      {published ? (
        <Notice tone="success">
          <p className="font-medium">Send this link to the client</p>
          <p className="mt-1 break-all rounded-xl border border-white/60 bg-white/45 p-2.5 font-mono text-xs text-slate-900 backdrop-blur-sm">{fullUrl}</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <CopyButton text={fullUrl} label="Copy link" />
            <span className="text-xs">
              Expires {formatDateTime(published.link.expires_at)}. This link is shown only once. To share
              again, publish again.
            </span>
          </div>
        </Notice>
      ) : null}

      {questionLinks.length > 0 ? (
        <Card title="Links already published">
          <ul className="space-y-2">
            {questionLinks.map((l) => (
              <li key={l.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span>
                  Link #{l.id}, expires {formatDateTime(l.expires_at)}{" "}
                  {l.revoked ? <Badge tone="red">Revoked</Badge> : <Badge tone="green">Active</Badge>}
                </span>
                {!l.revoked ? (
                  <Button
                    variant="secondary"
                    onClick={() => void onRevoke(l.id)}
                    loading={revokeBusy === l.id}
                  >
                    Revoke
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}
