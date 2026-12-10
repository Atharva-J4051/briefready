import type { ButtonHTMLAttributes, ReactNode } from "react";
import { ApiError } from "@/lib/api";

// Small shared building blocks. No hooks here, so these work in server and client files.

export const inputCls =
  "block w-full rounded-xl border border-white/70 bg-white/42 px-3.5 py-2.5 text-sm text-slate-900 shadow-inner shadow-slate-900/[0.04] backdrop-blur-xl transition-all placeholder:text-slate-500/80 focus:border-white focus:bg-white/68 disabled:bg-white/25";

type ButtonVariant = "primary" | "secondary" | "danger";

const buttonCls: Record<ButtonVariant, string> = {
  primary:
    "bg-gradient-to-b from-sky-400/90 to-indigo-600/95 text-white backdrop-blur-md shadow-[0_10px_24px_-8px_rgba(79,70,229,0.55),inset_0_1.5px_0_rgba(255,255,255,0.6)] ring-1 ring-white/40 hover:from-sky-400 hover:to-indigo-500 hover:shadow-[0_14px_30px_-8px_rgba(79,70,229,0.65),inset_0_1.5px_0_rgba(255,255,255,0.75)] disabled:from-sky-300/75 disabled:to-indigo-300/75 disabled:shadow-none",
  secondary:
    "liquid-glass-subtle text-slate-800 hover:bg-white/55 hover:border-white/85 hover:text-slate-950 disabled:text-slate-400",
  danger:
    "bg-gradient-to-b from-rose-400/90 to-red-600/95 text-white backdrop-blur-md shadow-[0_10px_24px_-8px_rgba(225,29,72,0.5),inset_0_1.5px_0_rgba(255,255,255,0.55)] ring-1 ring-white/35 hover:from-rose-400 hover:to-red-500 disabled:from-rose-300/75 disabled:to-red-300/75 disabled:shadow-none",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  loading?: boolean;
}

export function Button({
  variant = "primary",
  loading = false,
  disabled,
  children,
  className = "",
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading}
      className={`liquid-btn inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-sm font-medium disabled:cursor-not-allowed ${buttonCls[variant]} ${className}`}
      {...rest}
    >
      {loading ? "Please wait…" : children}
    </button>
  );
}

export function Field({
  id,
  label,
  hint,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-slate-800">
        {label}
      </label>
      {children}
      {hint ? <p className="text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}

type BadgeTone = "gray" | "green" | "amber" | "blue" | "red" | "indigo";

const badgeCls: Record<BadgeTone, string> = {
  gray: "border-white/70 bg-white/35 text-slate-800",
  green: "border-emerald-200/80 bg-emerald-200/45 text-emerald-950",
  amber: "border-amber-200/80 bg-amber-200/45 text-amber-950",
  blue: "border-sky-200/80 bg-sky-200/45 text-sky-950",
  red: "border-rose-200/80 bg-rose-200/45 text-rose-950",
  indigo: "border-indigo-200/80 bg-indigo-200/45 text-indigo-950",
};

export function Badge({ tone = "gray", children }: { tone?: BadgeTone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium backdrop-blur-sm ${badgeCls[tone]}`}
    >
      {children}
    </span>
  );
}

export function Card({
  title,
  children,
  className = "",
}: {
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`liquid-glass glass-enter rounded-2xl p-5 ${className}`}>
      {title ? <h2 className="mb-3.5 text-base font-semibold tracking-tight text-slate-900">{title}</h2> : null}
      {children}
    </section>
  );
}

export function Loading({ text = "Loading…" }: { text?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2.5 py-8 text-sm text-slate-600">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-sky-500/30 border-t-sky-600" />
      <span>{text}</span>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="liquid-glass-subtle glass-enter rounded-2xl border-dashed border-slate-300/80 p-7 text-center text-sm text-slate-600">
      {children}
    </div>
  );
}

export function Notice({
  tone = "info",
  children,
}: {
  tone?: "info" | "success" | "warning";
  children: ReactNode;
}) {
  const cls =
    tone === "success"
      ? "border-emerald-200/75 bg-emerald-100/45 text-emerald-950"
      : tone === "warning"
        ? "border-amber-200/75 bg-amber-100/45 text-amber-950"
        : "border-sky-200/75 bg-sky-100/45 text-sky-950";
  return (
    <div
      role="status"
      className={`glass-enter rounded-2xl border p-3.5 text-sm shadow-sm backdrop-blur-xl ${cls}`}
    >
      {children}
    </div>
  );
}

/** Shows any thrown value as a plain message. Never a stack trace. */
export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  let message = "Something went wrong. Please try again.";
  let extra: string[] = [];
  if (error instanceof ApiError) {
    message = error.message;
    extra = error.validation.map((v) => `${String(v.loc[v.loc.length - 1])}: ${v.msg}`);
  } else if (typeof error === "string") {
    message = error;
  }
  return (
    <div
      role="alert"
      className="glass-enter rounded-2xl border border-rose-200/85 bg-rose-50/80 p-3.5 text-sm text-rose-900 backdrop-blur-md"
    >
      <p>{message}</p>
      {extra.length > 1 ? (
        <ul className="mt-1 list-disc pl-5">
          {extra.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
