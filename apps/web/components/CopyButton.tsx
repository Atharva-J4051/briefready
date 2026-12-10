"use client";

import { useState } from "react";
import { copyText } from "@/lib/hooks";
import { Button } from "./ui";

export default function CopyButton({
  text,
  label = "Copy",
}: {
  text: string;
  label?: string;
}) {
  const [state, setState] = useState<"idle" | "ok" | "fail">("idle");

  async function onClick() {
    const ok = await copyText(text);
    setState(ok ? "ok" : "fail");
    window.setTimeout(() => setState("idle"), 2000);
  }

  return (
    <Button variant="secondary" onClick={onClick}>
      {state === "ok" ? "Copied" : state === "fail" ? "Copy failed, select the text" : label}
    </Button>
  );
}
