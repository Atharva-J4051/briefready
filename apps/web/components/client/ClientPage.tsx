"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ClientLinkInfo } from "@/lib/types";
import { Loading } from "../ui";
import ClientQuestions from "./ClientQuestions";
import ClientConfirm from "./ClientConfirm";
import { ClientProblem, clientErrorMessage } from "./shared";

export default function ClientPage({ token }: { token: string }) {
  const [info, setInfo] = useState<ClientLinkInfo | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api.client
      .getLink(token)
      .then((i) => {
        if (!cancelled) setInfo(i);
      })
      .catch((err: unknown) => {
        if (!cancelled) setProblem(clientErrorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (problem) return <ClientProblem message={problem} />;
  if (!info) return <Loading />;
  if (info.kind === "questions") return <ClientQuestions token={token} />;
  return <ClientConfirm token={token} />;
}
