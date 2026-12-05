"use client";

import { useCallback, useEffect, useState } from "react";

import { ChatPanel } from "@/components/ChatPanel";
import { DocumentPanel } from "@/components/DocumentPanel";
import { StatusBadge } from "@/components/StatusBadge";
import {
  errorMessage,
  fetchHealth,
  listDocuments,
  type DocumentItem,
  type HealthState,
} from "@/lib/api";

const HEALTH_POLL_MS = 20_000;

export default function Home() {
  const [health, setHealth] = useState<HealthState>({ kind: "checking" });
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const online = health.kind === "online";

  useEffect(() => {
    let active = true;
    const check = async () => {
      const state = await fetchHealth();
      if (active) setHealth(state);
    };
    void check();
    const timer = setInterval(check, HEALTH_POLL_MS);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const loadDocuments = useCallback(async () => {
    try {
      const items = await listDocuments();
      setDocuments(items);
      setDocumentsError(null);
      // Forget selections that no longer exist on the server.
      setSelectedIds((current) => current.filter((id) => items.some((item) => item.id === id)));
    } catch (error) {
      setDocumentsError(errorMessage(error));
    } finally {
      setDocumentsLoading(false);
    }
  }, []);

  // (Re)load the list whenever the backend becomes reachable.
  useEffect(() => {
    if (online) void loadDocuments();
  }, [online, loadDocuments]);

  const waitingForBackend = health.kind === "checking";
  const backendMessage =
    health.kind === "offline"
      ? "No se pudo conectar con el backend. Comprueba que Uvicorn esté en ejecución."
      : health.kind === "degraded"
        ? health.detail
        : null;

  return (
    <div className="mx-auto flex min-h-dvh max-w-[1400px] flex-col gap-4 p-4 lg:h-dvh lg:p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span
            className="flex size-10 items-center justify-center rounded-xl bg-accent text-lg font-bold text-accent-fg"
            aria-hidden="true"
          >
            D
          </span>
          <div>
            <h1 className="text-lg font-semibold leading-tight">DocuMind RAG</h1>
            <p className="text-sm text-muted">Respuestas con citas de archivo, sección y página</p>
          </div>
        </div>
        <StatusBadge health={health} />
      </header>

      {backendMessage && (
        <p role="alert" className="rounded-xl bg-danger-soft px-4 py-3 text-sm text-danger">
          {backendMessage}
        </p>
      )}

      <main className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <DocumentPanel
          documents={documents}
          loading={waitingForBackend || (online && documentsLoading)}
          error={online ? documentsError : null}
          disabled={!online}
          selectedIds={selectedIds}
          onToggleSelected={(id) =>
            setSelectedIds((current) =>
              current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
            )
          }
          onClearSelection={() => setSelectedIds([])}
          onUploaded={(document) => setDocuments((current) => [document, ...current])}
          onDeleted={(id) => {
            setDocuments((current) => current.filter((item) => item.id !== id));
            setSelectedIds((current) => current.filter((item) => item !== id));
          }}
        />
        <ChatPanel disabled={!online} documentCount={documents.length} selectedIds={selectedIds} />
      </main>
    </div>
  );
}
