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

  return (
    <nav aria-label="Main" className="flex items-center gap-4 text-sm">
      {loggedIn ? (
        <>
          <Link href="/" className="text-slate-700 hover:text-indigo-700">
            Projects
          </Link>
          <Link href="/projects/new" className="text-slate-700 hover:text-indigo-700">
            New project
          </Link>
          <button type="button" onClick={logout} className="text-slate-700 hover:text-red-700">
            Log out
          </button>
        </>
      ) : (
        <Link href="/login" className="text-slate-700 hover:text-indigo-700">
          Log in
        </Link>
      )}
    </nav>
  );
}
