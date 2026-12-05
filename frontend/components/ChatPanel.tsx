"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { CitationCard } from "@/components/CitationCard";
import { SearchIcon, SendIcon, Spinner } from "@/components/icons";
import { errorMessage, queryDocuments, type QueryResponse } from "@/lib/api";

const TOP_K_OPTIONS = [3, 5, 8, 10, 15];
const REFERENCE_RE = /(\[\d+\])/g;

interface Exchange {
  id: number;
  question: string;
  scope: string;
  status: "loading" | "done" | "error";
  response?: QueryResponse;
  error?: string;
}

interface ChatPanelProps {
  disabled: boolean;
  documentCount: number;
  selectedIds: string[];
}

export function ChatPanel({ disabled, documentCount, selectedIds }: ChatPanelProps) {
  const [question, setQuestion] = useState("");
  const [topK, setTopK] = useState(5);
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [highlighted, setHighlighted] = useState<string | null>(null);
  const nextId = useRef(1);
  const endRef = useRef<HTMLDivElement>(null);

  const busy = exchanges.some((exchange) => exchange.status === "loading");
  const canSend = !disabled && !busy && question.trim().length > 0;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [exchanges]);

  async function send() {
    const text = question.trim();
    if (!canSend || !text) return;

    const id = nextId.current++;
    const scope =
      selectedIds.length === 0
        ? "todos los documentos"
        : `${selectedIds.length} ${selectedIds.length === 1 ? "documento" : "documentos"}`;
    setExchanges((current) => [...current, { id, question: text, scope, status: "loading" }]);
    setQuestion("");

    const patch = (update: Partial<Exchange>) =>
      setExchanges((current) =>
        current.map((exchange) => (exchange.id === id ? { ...exchange, ...update } : exchange)),
      );
    try {
      const response = await queryDocuments({
        question: text,
        top_k: topK,
        ...(selectedIds.length > 0 ? { document_ids: selectedIds } : {}),
      });
      patch({ status: "done", response });
    } catch (queryError) {
      patch({ status: "error", error: errorMessage(queryError) });
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void send();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send();
    }
  }

  function focusCitation(exchangeId: number, number: number) {
    const id = citationId(exchangeId, number);
    setHighlighted(id);
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  return (
    <section
      aria-labelledby="chat-heading"
      className="flex min-h-[32rem] flex-col rounded-2xl border border-border bg-surface lg:min-h-0"
    >
      <header className="border-b border-border px-5 py-4">
        <h2 id="chat-heading" className="text-base font-semibold">
          Pregunta a tu documentación
        </h2>
        <p className="mt-0.5 text-sm text-muted">
          Las respuestas se basan únicamente en los documentos indexados e incluyen sus citas.
        </p>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5" aria-live="polite">
        {exchanges.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 py-10 text-center">
            <SearchIcon className="size-8 text-muted" />
            <p className="font-medium">
              {documentCount === 0
                ? "Sube un documento para empezar"
                : "Haz una pregunta sobre tus documentos"}
            </p>
            <p className="max-w-sm text-sm text-muted">
              {documentCount === 0
                ? "Cuando haya documentos indexados podrás preguntar y ver de qué archivo, sección y página sale cada respuesta."
                : "Por ejemplo: «¿Cómo configuro la base de datos?». Marca documentos en el panel para limitar la búsqueda."}
            </p>
          </div>
        ) : (
          <ol className="space-y-8">
            {exchanges.map((exchange) => (
              <li key={exchange.id} className="space-y-3">
                <div className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-accent-fg">
                    <p className="whitespace-pre-wrap text-sm">{exchange.question}</p>
                  </div>
                </div>
                <p className="text-right text-xs text-muted">Buscado en {exchange.scope}</p>

                {exchange.status === "loading" && (
                  <p className="flex items-center gap-2 text-sm text-muted">
                    <Spinner /> Buscando en la documentación…
                  </p>
                )}

                {exchange.status === "error" && (
                  <p role="alert" className="rounded-xl bg-danger-soft px-4 py-3 text-sm text-danger">
                    {exchange.error}
                  </p>
                )}

                {exchange.status === "done" && exchange.response && (
                  <Answer
                    exchangeId={exchange.id}
                    response={exchange.response}
                    highlighted={highlighted}
                    onReferenceClick={focusCitation}
                  />
                )}
              </li>
            ))}
          </ol>
        )}
        <div ref={endRef} />
      </div>

      <form onSubmit={handleSubmit} className="border-t border-border p-4">
        <label htmlFor="question" className="sr-only">
          Pregunta
        </label>
        <div className="flex items-end gap-2 rounded-xl border border-border bg-bg p-2 focus-within:border-accent">
          <textarea
            id="question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={handleKeyDown}
            disabled={disabled}
            rows={2}
            maxLength={2000}
            placeholder={
              disabled ? "El backend no está disponible…" : "Escribe tu pregunta y pulsa Enter"
            }
            className="max-h-40 min-h-11 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-muted disabled:cursor-not-allowed"
          />
          <button
            type="submit"
            disabled={!canSend}
            aria-label="Enviar pregunta"
            className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-fg transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-40"
          >
            {busy ? <Spinner /> : <SendIcon className="size-5" />}
          </button>
        </div>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
          <label className="flex items-center gap-1.5">
            Fragmentos a recuperar
            <select
              value={topK}
              onChange={(event) => setTopK(Number(event.target.value))}
              className="rounded-md border border-border bg-surface px-1.5 py-1 text-fg"
            >
              {TOP_K_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
          <span>
            {selectedIds.length === 0
              ? "Buscando en todos los documentos"
              : `Filtro activo: ${selectedIds.length} ${
                  selectedIds.length === 1 ? "documento" : "documentos"
                }`}
          </span>
        </div>
      </form>
    </section>
  );
}

function citationId(exchangeId: number, number: number): string {
  return `citation-${exchangeId}-${number}`;
}

interface AnswerProps {
  exchangeId: number;
  response: QueryResponse;
  highlighted: string | null;
  onReferenceClick: (exchangeId: number, number: number) => void;
}

function Answer({ exchangeId, response, highlighted, onReferenceClick }: AnswerProps) {
  const { answer, citations, ai_mode: aiMode } = response;

  return (
    <div className="space-y-3">
      <div className="rounded-2xl rounded-tl-md bg-surface-2 px-4 py-3">
        <p className="whitespace-pre-wrap text-sm leading-relaxed">
          {answer.split(REFERENCE_RE).map((part, index) => {
            const number = /^\[\d+\]$/.test(part) ? Number(part.slice(1, -1)) : 0;
            if (number < 1 || number > citations.length) return part;
            // "[n]" in the answer refers to citations[n - 1].
            return (
              <button
                key={index}
                type="button"
                onClick={() => onReferenceClick(exchangeId, number)}
                title={`Ver la cita ${number}`}
                className="mx-0.5 rounded bg-accent-soft px-1.5 text-xs font-semibold text-accent hover:underline"
              >
                {number}
              </button>
            );
          })}
        </p>
        <p className="mt-2 text-xs text-muted">
          {aiMode === "gemini" ? "Generado con Gemini" : "Modo demo"} ·{" "}
          {citations.length === 0
            ? "sin fragmentos relevantes"
            : `${citations.length} ${citations.length === 1 ? "cita" : "citas"}`}
        </p>
      </div>

      {citations.length > 0 && (
        <details open className="group">
          <summary className="cursor-pointer select-none rounded text-sm font-medium text-muted hover:text-fg">
            Citas exactas ({citations.length})
          </summary>
          <div className="mt-2 grid gap-2.5 xl:grid-cols-2">
            {citations.map((citation, index) => {
              const id = citationId(exchangeId, index + 1);
              return (
                <CitationCard
                  key={id}
                  id={id}
                  number={index + 1}
                  citation={citation}
                  highlighted={highlighted === id}
                />
              );
            })}
          </div>
        </details>
      )}
    </div>
  );
}
