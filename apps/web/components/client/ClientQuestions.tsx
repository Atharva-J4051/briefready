"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api } from "@/lib/api";
import type { AnswerBody, ClientQuestionsResponse } from "@/lib/types";
import { Button, Card, Loading, inputCls } from "../ui";
import { ClientProblem, clientErrorMessage } from "./shared";

const MAX_ANSWER = 1000; // contract R12

type Choice = number | "custom" | "not_sure" | null;

export default function ClientQuestions({ token }: { token: string }) {
  const [data, setData] = useState<ClientQuestionsResponse | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [choice, setChoice] = useState<Choice>(null);
  const [customText, setCustomText] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.client.getQuestions(token));
      setProblem(null);
    } catch (err) {
      setProblem(clientErrorMessage(err));
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  if (problem) return <ClientProblem message={problem} />;
  if (!data) return <Loading />;

  const lang = data.language;
  const current = data.questions.find((q) => q.status === "published") ?? null;
  const percent = data.total === 0 ? 0 : Math.round((data.answered / data.total) * 100);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!current || choice === null) {
      setFormError("Please choose an answer first.");
      return;
    }
    let body: AnswerBody;
    if (choice === "not_sure") {
      body = { question_id: current.id, answer_kind: "not_sure" };
    } else if (choice === "custom") {
      const t = customText.trim();
      if (!t) {
        setFormError("Please type your answer.");
        return;
      }
      if (Array.from(t).length > MAX_ANSWER) {
        setFormError(`Please keep your answer under ${MAX_ANSWER} characters.`);
        return;
      }
      body = { question_id: current.id, answer_kind: "custom", answer_text: t, lang };
    } else {
      body = { question_id: current.id, answer_kind: "option", option_index: choice, lang };
    }

    setBusy(true);
    setFormError(null);
    try {
      await api.client.answer(token, body);
      setChoice(null);
      setCustomText("");
      await load(); // refresh progress and the next question
    } catch (err) {
      setFormError(clientErrorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-lg space-y-4">
      <div>
        <h1 className="text-xl font-semibold">A few quick questions</h1>
        <p className="mt-1 text-sm text-slate-600">
          Your answers help the freelancer understand exactly what you need. No login is needed.
        </p>
      </div>

      <div aria-label="Progress">
        <div className="flex justify-between text-xs text-slate-600">
          <span>
            {data.answered} of {data.total} answered
          </span>
          <span>{percent}%</span>
        </div>
        <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-200">
          <div className="h-full bg-indigo-600" style={{ width: `${percent}%` }} />
        </div>
      </div>

      {data.total === 0 ? (
        <Card>
          <p className="text-sm text-slate-700">There are no questions for you right now. Thank you!</p>
        </Card>
      ) : current === null ? (
        <Card>
          <p className="text-base font-medium text-slate-900">Thank you!</p>
          <p className="mt-1 text-sm text-slate-700">
            You have answered all the questions. The freelancer will get back to you.
          </p>
        </Card>
      ) : (
        <Card>
          <form onSubmit={onSubmit} className="space-y-4" noValidate>
            <fieldset className="space-y-3">
              <legend className="text-base font-medium text-slate-900">{current.text[lang]}</legend>

              {current.glossary_terms.length > 0 ? (
                <p className="text-xs text-slate-500">Words used here: {current.glossary_terms.join(", ")}</p>
              ) : null}

              <details>
                <summary className="cursor-pointer text-sm text-indigo-700">Why are we asking this?</summary>
                <p className="mt-1 text-sm text-slate-700">{current.why_it_matters[lang]}</p>
              </details>

              <div className="space-y-2">
                {current.options.map((o, i) => (
                  <label
                    key={i}
                    className="flex cursor-pointer items-start gap-3 rounded-md border border-slate-300 p-3 text-sm has-[:checked]:border-indigo-600 has-[:checked]:bg-indigo-50"
                  >
                    <input
                      type="radio"
                      name="answer"
                      checked={choice === i}
                      onChange={() => setChoice(i)}
                      className="mt-0.5"
                    />
                    <span>{o[lang]}</span>
                  </label>
                ))}

                <label className="flex cursor-pointer items-start gap-3 rounded-md border border-slate-300 p-3 text-sm has-[:checked]:border-indigo-600 has-[:checked]:bg-indigo-50">
                  <input
                    type="radio"
                    name="answer"
                    checked={choice === "custom"}
                    onChange={() => setChoice("custom")}
                    className="mt-0.5"
                  />
                  <span>Something else</span>
                </label>
                {choice === "custom" ? (
                  <div>
                    <label htmlFor="custom_answer" className="sr-only">
                      Your answer
                    </label>
                    <textarea
                      id="custom_answer"
                      rows={3}
                      value={customText}
                      onChange={(e) => setCustomText(e.target.value)}
                      className={inputCls}
                      placeholder="Type your answer"
                    />
                    <p className="text-xs text-slate-500">
                      {Array.from(customText).length} / {MAX_ANSWER}
                    </p>
                  </div>
                ) : null}

                <label className="flex cursor-pointer items-start gap-3 rounded-md border border-slate-300 p-3 text-sm has-[:checked]:border-indigo-600 has-[:checked]:bg-indigo-50">
                  <input
                    type="radio"
                    name="answer"
                    checked={choice === "not_sure"}
                    onChange={() => setChoice("not_sure")}
                    className="mt-0.5"
                  />
                  <span>Not sure</span>
                </label>
              </div>
            </fieldset>

            {formError ? (
              <p role="alert" className="text-sm text-red-700">
                {formError}
              </p>
            ) : null}

            <Button type="submit" loading={busy} className="w-full">
              Save answer
            </Button>
          </form>
        </Card>
      )}
    </div>
  );
}
