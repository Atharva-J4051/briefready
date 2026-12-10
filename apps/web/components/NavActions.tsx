"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, isLoggedIn } from "@/lib/api";

// Navigation for freelancer pages. Hidden on client pages (/c/...), which are public.
export default function NavActions() {
  const pathname = usePathname();
  const router = useRouter();
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    setLoggedIn(isLoggedIn());
  }, [pathname]);

  if (pathname.startsWith("/c/")) return null;

  function logout() {
    api.logout();
    setLoggedIn(false);
    router.push("/login");
  }

  const navLinkCls = (active: boolean) =>
    `liquid-btn rounded-full px-3.5 py-1.5 text-sm font-medium ${
      active
        ? "liquid-pill-active text-slate-900"
        : "text-slate-700 hover:bg-white/40 hover:text-slate-950"
    }`;

  return (
    <nav aria-label="Main" className="flex flex-wrap items-center gap-1.5 rounded-full border border-white/55 bg-white/20 p-1 backdrop-blur-md">
      {loggedIn ? (
        <>
          <Link href="/" className={navLinkCls(pathname === "/")}>
            Projects
          </Link>
          <Link href="/projects/new" className={navLinkCls(pathname === "/projects/new")}>
            New project
          </Link>
          <button
            type="button"
            onClick={logout}
            className="liquid-btn rounded-full px-3.5 py-1.5 text-sm font-medium text-slate-600 hover:bg-red-500/10 hover:text-red-700"
          >
            Log out
          </button>
        </>
      ) : (
        <Link href="/login" className={navLinkCls(pathname === "/login")}>
          Log in
        </Link>
      )}
    </nav>
  );
}
