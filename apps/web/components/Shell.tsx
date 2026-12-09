import Link from "next/link";
import type { ReactNode } from "react";
import NavActions from "./NavActions";

// Responsive page shell. The header and footer are hidden when printing a brief.
export default function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white print:hidden">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2 px-4 py-3">
          <Link href="/" className="text-lg font-semibold text-indigo-700">
            BriefReady
          </Link>
          <NavActions />
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 print:max-w-none print:p-0">
        {children}
      </main>
      <footer className="border-t border-slate-200 bg-white print:hidden">
        <p className="mx-auto max-w-5xl px-4 py-3 text-xs text-slate-500">
          BriefReady keeps a dated record of what was agreed. It is not legal advice.
        </p>
      </footer>
    </div>
  );
}
