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
    <div className="mx-auto max-w-sm">
      <Card title="Log in">
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Field id="email" label="Email">
            <input
              id="email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={inputCls}
            />
          </Field>
          <Field id="password" label="Password">
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={inputCls}
            />
          </Field>
          <ErrorBox error={error} />
          <Button type="submit" loading={busy} disabled={!email || !password} className="w-full">
            Log in
          </Button>
        </form>
      </Card>
    </div>
  );
}
