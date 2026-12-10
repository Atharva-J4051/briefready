"use client";

import { useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import { api } from "@/lib/api";
import { formatDateTime, splitList } from "@/lib/format";
import type { Source, WhatsAppPreview } from "@/lib/types";
import { Badge, Button, Card, Empty, ErrorBox, Field, Notice, inputCls } from "../ui";
import type { TabProps } from "./types";

const MAX_TEXT = 50000; // contract R12
const MAX_FILE_BYTES = 2 * 1024 * 1024; // contract R12 (2 MB)

const KIND_LABEL: Record<Source["kind"], string> = {
  text: "Pasted text",
  whatsapp: "WhatsApp chat",
  change_message: "Later client message",
  client_answer: "Client answer",
};

export default function SourceTab({ projectId, detail, reload, goTo }: TabProps) {
  const [saved, setSaved] = useState<string | null>(null);
  const sources = detail.sources.filter((s) => s.kind === "text" || s.kind === "whatsapp");

  function onSaved(message: string) {
    setSaved(message);
    void reload();
  }

  return (
    <div className="space-y-4">
      {saved ? (
        <Notice tone="success">
          {saved}{" "}
          <button type="button" className="font-medium underline" onClick={() => goTo("analysis")}>
            Go to Analysis
          </button>
        </Notice>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <TextForm projectId={projectId} onSaved={onSaved} />
        <WhatsAppImport projectId={projectId} onSaved={onSaved} />
      </div>

      <Card title="Saved client messages">
        {sources.length === 0 ? (
          <Empty>Nothing added yet. Paste a message or import a chat above.</Empty>
        ) : (
          <ul className="space-y-3">
            {sources.map((s) => (
              <li key={s.id} className="liquid-glass-subtle rounded-2xl p-3.5">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Badge tone="indigo">{KIND_LABEL[s.kind]}</Badge>
                  <span className="text-slate-600">{formatDateTime(s.created_at)}</span>
                  <span className="text-slate-500">{Array.from(s.canonical_text).length} characters</span>
                </div>
                <details className="mt-2">
                  <summary className="cursor-pointer text-sm text-indigo-700">
                    Show the saved text (private details hidden)
                  </summary>
                  <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-xl border border-white/55 bg-white/35 p-2.5 text-xs text-slate-800 backdrop-blur-sm">
                    {s.redacted_text}
                  </pre>
                </details>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function TextForm({
  projectId,
  onSaved,
}: {
  projectId: number;
  onSaved: (message: string) => void;
}) {
  const [text, setText] = useState("");
  const [hide, setHide] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const length = Array.from(text).length;
  const tooLong = length > MAX_TEXT;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (!text.trim()) {
      setError("Please paste the client's message first.");
      return;
    }
    if (tooLong) {
      setError(`The text is too long. The limit is ${MAX_TEXT.toLocaleString("en-IN")} characters.`);
      return;
    }
    setBusy(true);
    try {
      const extra = splitList(hide);
      await api.addTextSource(projectId, {
        raw_text: text,
        ...(extra.length > 0 ? { extra_hide: extra } : {}),
      });
      setText("");
      setHide("");
      onSaved("Client message saved.");
    } catch (err) {
      setError(err); // includes the API's 413 too_large message
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Paste the client's message">
      <form onSubmit={onSubmit} className="space-y-3" noValidate>
        <Field id="raw_text" label="Client message">
          <textarea
            id="raw_text"
            rows={8}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className={inputCls}
          />
        </Field>
        <p className={`text-xs ${tooLong ? "font-medium text-red-700" : "text-slate-500"}`}>
          {length.toLocaleString("en-IN")} / {MAX_TEXT.toLocaleString("en-IN")} characters
        </p>
        <Field
          id="extra_hide_text"
          label="Extra words to hide (optional)"
          hint="One per line or separated by commas, for example a client's company name."
        >
          <textarea
            id="extra_hide_text"
            rows={2}
            value={hide}
            onChange={(e) => setHide(e.target.value)}
            className={inputCls}
          />
        </Field>
        <ErrorBox error={error} />
        <Button type="submit" loading={busy} disabled={!text.trim() || tooLong}>
          Save message
        </Button>
      </form>
    </Card>
  );
}

function WhatsAppImport({
  projectId,
  onSaved,
}: {
  projectId: number;
  onSaved: (message: string) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [hide, setHide] = useState("");
  const [preview, setPreview] = useState<WhatsAppPreview | null>(null);
  const [sender, setSender] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function onFile(e: ChangeEvent<HTMLInputElement>) {
    setError(null);
    setPreview(null);
    setSender("");
    const f = e.target.files?.[0] ?? null;
    if (!f) {
      setFile(null);
      return;
    }
    if (!f.name.toLowerCase().endsWith(".txt")) {
      setFile(null);
      e.target.value = "";
      setError("Only .txt chat exports are accepted. Zip files are not supported yet.");
      return;
    }
    if (f.size > MAX_FILE_BYTES) {
      setFile(null);
      e.target.value = "";
      setError("That file is larger than 2 MB. Please export a shorter chat.");
      return;
    }
    setFile(f);
  }

  async function runPreview(chosenSender?: string) {
    if (!file) return;
    setError(null);
    setBusy(true);
    try {
      const extra = splitList(hide);
      const result = await api.previewWhatsApp(
        file,
        chosenSender || undefined,
        extra.length > 0 ? extra : undefined,
      );
      setPreview(result);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function onChooseSender(value: string) {
    setSender(value);
    if (value) await runPreview(value);
  }

  async function onSave() {
    if (!file || !sender) return;
    setError(null);
    setBusy(true);
    try {
      const extra = splitList(hide);
      await api.addWhatsAppSource(projectId, file, sender, extra.length > 0 ? extra : undefined);
      setFile(null);
      setPreview(null);
      setSender("");
      setHide("");
      onSaved("WhatsApp chat saved.");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Import a WhatsApp chat">
      <div className="space-y-3">
        <Field
          id="wa_file"
          label="Chat export (.txt)"
          hint="In WhatsApp: open the chat, Export chat, Without media. Nothing is saved until you review it."
        >
          <input
            id="wa_file"
            type="file"
            accept=".txt,text/plain"
            onChange={onFile}
            className="block w-full text-sm file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-2"
          />
        </Field>
        <Field
          id="extra_hide_wa"
          label="Extra words to hide (optional)"
          hint="One per line or separated by commas."
        >
          <textarea
            id="extra_hide_wa"
            rows={2}
            value={hide}
            onChange={(e) => setHide(e.target.value)}
            className={inputCls}
          />
        </Field>

        <Button variant="secondary" onClick={() => void runPreview(sender || undefined)} disabled={!file} loading={busy && !preview}>
          Read and preview
        </Button>

        <ErrorBox error={error} />

        {preview ? (
          <div className="space-y-3">
            <p className="text-sm text-slate-700">
              Found {preview.message_count} messages from {preview.participants.length} people.{" "}
              {preview.skipped_count} lines were skipped.
            </p>

            <Field id="wa_sender" label="Which one is the client?">
              <select
                id="wa_sender"
                value={sender}
                onChange={(e) => void onChooseSender(e.target.value)}
                className={inputCls}
              >
                <option value="">Choose a name…</option>
                {preview.participants.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </Field>

            <div>
              <p className="mb-1 text-sm font-medium text-slate-800">Preview (private details hidden)</p>
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs text-slate-800">
                {preview.preview_text}
              </pre>
            </div>

            <details>
              <summary className="cursor-pointer text-sm text-indigo-700">
                What was hidden ({preview.replacements.length})
              </summary>
              {preview.replacements.length === 0 ? (
                <p className="mt-2 text-sm text-slate-600">Nothing was hidden.</p>
              ) : (
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="text-slate-500">
                        <th className="py-1 pr-3">Replaced with</th>
                        <th className="py-1 pr-3">Kind</th>
                        <th className="py-1">Original</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.replacements.map((r, i) => (
                        <tr key={`${r.token}-${i}`} className="border-t border-slate-100">
                          <td className="py-1 pr-3 font-mono">{r.token}</td>
                          <td className="py-1 pr-3">{r.type}</td>
                          <td className="py-1">{r.original}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </details>

            <Button onClick={() => void onSave()} disabled={!sender} loading={busy}>
              Save this chat to the project
            </Button>
            {!sender ? <p className="text-xs text-slate-500">Choose the client's name to continue.</p> : null}
          </div>
        ) : null}
      </div>
    </Card>
  );
}
