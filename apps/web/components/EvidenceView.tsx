import { contextAround } from "@/lib/format";
import type { Evidence, Source } from "@/lib/types";
import { Badge } from "./ui";

// Shows a quote highlighted inside its source. Offsets are code points of the
// source's canonical_text (see contextAround). Unverified quotes get no fake highlight.
export default function EvidenceView({
  evidence,
  sources,
}: {
  evidence: Evidence;
  sources: Source[];
}) {
  const source = sources.find((s) => s.id === evidence.source_id);
  const ctx =
    evidence.match_type !== "unverified" && source
      ? contextAround(source.canonical_text, evidence.start_offset, evidence.end_offset)
      : null;

  if (!ctx) {
    return (
      <div className="rounded-md border border-amber-200 bg-amber-50 p-2 text-sm">
        <Badge tone="amber">Needs human review</Badge>
        <p className="mt-1 text-slate-800">
          The AI gave this quote, but it was not found in the client&apos;s words:
        </p>
        <p className="mt-1 italic text-slate-700">&ldquo;{evidence.quote}&rdquo;</p>
      </div>
    );
  }

  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 p-2 text-sm">
      <div className="mb-1">
        <Badge tone={evidence.match_type === "exact" ? "green" : "blue"}>
          {evidence.match_type === "exact" ? "Exact match" : "Approximate match"}
        </Badge>
      </div>
      <p className="whitespace-pre-wrap text-slate-700">
        {ctx.before}
        <mark className="rounded bg-yellow-200 px-0.5 text-slate-900">{ctx.match}</mark>
        {ctx.after}
      </p>
    </div>
  );
}
