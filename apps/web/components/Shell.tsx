import Link from "next/link";
import type { ReactNode } from "react";
import NavActions from "./NavActions";

// Responsive Apple Liquid Glass shell. Header, ambient orbs, and footer are hidden when printing.
export default function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="relative flex min-h-screen flex-col overflow-x-clip">
      {/* Ambient liquid aurora field refracted behind frosted glass surfaces */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden print:hidden">
        <div className="liquid-orb absolute -left-28 -top-24 h-[28rem] w-[28rem] rounded-full bg-sky-400/50 blur-3xl" />
        <div
          className="liquid-orb absolute -right-24 top-16 h-[26rem] w-[26rem] rounded-full bg-indigo-400/45 blur-3xl"
          style={{ animationDelay: "-5s" }}
        />
        <div
          className="liquid-orb absolute bottom-6 left-1/4 h-[26rem] w-[26rem] rounded-full bg-fuchsia-300/35 blur-3xl"
          style={{ animationDelay: "-10s" }}
        />
        <div
          className="liquid-orb absolute -bottom-16 right-1/5 h-80 w-80 rounded-full bg-teal-300/40 blur-3xl"
          style={{ animationDelay: "-2s" }}
        />
      </div>

      <header className="sticky top-3 z-30 mx-auto w-full max-w-5xl px-3 sm:px-4 print:hidden">
        <div className="liquid-glass flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-2.5">
          <Link href="/" className="group inline-flex items-center gap-2.5 rounded-xl px-1 py-0.5">
            <span
              aria-hidden="true"
              className="flex h-7 w-7 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 text-xs font-bold text-white shadow-sm shadow-sky-500/30 transition-transform duration-200 group-hover:scale-105"
            >
              B
            </span>
            <span className="text-base font-semibold tracking-tight text-slate-900">BriefReady</span>
          </Link>
          <NavActions />
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-7 print:max-w-none print:p-0">
        {children}
      </main>

      <footer className="mx-auto w-full max-w-5xl px-4 pb-5 pt-2 print:hidden">
        <p className="liquid-glass-subtle rounded-2xl px-4 py-2.5 text-center text-xs text-slate-600">
          BriefReady keeps a dated record of what was agreed. It is not legal advice.
        </p>
      </footer>
    </div>
  );
}
