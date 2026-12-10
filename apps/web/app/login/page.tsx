"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";
import { api, isApiError } from "@/lib/api";
import { Button, Card, ErrorBox, Field, inputCls } from "@/components/ui";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.login(email.trim(), password);
      router.push("/");
    } catch (err) {
      if (isApiError(err) && err.status === 401) {
        setError("Wrong email or password. Please check and try again.");
      } else {
        setError(err);
      }
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md pt-4">
      <Card className="p-6 sm:p-7">
        <div className="mb-5 space-y-1">
          <div className="inline-flex items-center gap-2 rounded-full border border-white/80 bg-white/70 px-3 py-1 text-xs font-medium text-sky-700">
            <span className="h-2 w-2 rounded-full bg-sky-500" aria-hidden="true" />
            <span>Freelancer workspace</span>
          </div>
          <h1 className="pt-1 text-xl font-semibold tracking-tight text-slate-900">Sign in to BriefReady</h1>
          <p className="text-sm text-slate-600">Turn messy client chats into crystal-clear project briefs.</p>
        </div>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Field id="email" label="Email">
            <input
              id="email"
              type="email"
              autoComplete="username"
              placeholder="admin@example.com"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={inputCls}
            />
          </Field>
          <Field id="password" label="Password">
            <div className="relative">
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={`${inputCls} pr-16`}
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-full px-2.5 py-0.5 text-xs font-medium text-slate-600 hover:bg-white/80 hover:text-slate-900"
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
          </Field>
          <ErrorBox error={error} />
          <Button type="submit" loading={busy} disabled={!email || !password} className="w-full py-2.5">
            Log in
          </Button>
        </form>
      </Card>
    </div>
  );
}
