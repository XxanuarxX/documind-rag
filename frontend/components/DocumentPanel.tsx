"use client";

import { useRef, useState } from "react";

import { FileIcon, Spinner, TrashIcon, UploadIcon } from "@/components/icons";
import { deleteDocument, errorMessage, uploadDocument, type DocumentItem } from "@/lib/api";

const ALLOWED_EXTENSIONS = [".pdf", ".md"];

interface UploadEntry {
  key: string;
  name: string;
  status: "uploading" | "done" | "error";
  message?: string;
}

interface DocumentPanelProps {
  documents: DocumentItem[];
  loading: boolean;
  error: string | null;
  disabled: boolean;
  selectedIds: string[];
  onToggleSelected: (id: string) => void;
  onClearSelection: () => void;
  onUploaded: (document: DocumentItem) => void;
  onDeleted: (id: string) => void;
}

function isAllowed(file: File): boolean {
  const name = file.name.toLowerCase();
  return ALLOWED_EXTENSIONS.some((extension) => name.endsWith(extension));
}

export function DocumentPanel({
  documents,
  loading,
  error,
  disabled,
  selectedIds,
  onToggleSelected,
  onClearSelection,
  onUploaded,
  onDeleted,
}: DocumentPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploads, setUploads] = useState<UploadEntry[]>([]);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const uploading = uploads.some((entry) => entry.status === "uploading");

  function patchUpload(key: string, patch: Partial<UploadEntry>) {
    setUploads((current) =>
      current.map((entry) => (entry.key === key ? { ...entry, ...patch } : entry)),
    );
  }

  async function handleFiles(fileList: FileList | null) {
    if (!fileList || fileList.length === 0 || disabled) return;
    const files = Array.from(fileList);
    const batch = Date.now();
    const entries: UploadEntry[] = files.map((file, index) =>
      isAllowed(file)
        ? { key: `${batch}-${index}`, name: file.name, status: "uploading" }
        : {
            key: `${batch}-${index}`,
            name: file.name,
            status: "error",
            message: "Formato no admitido. Usa .pdf o .md.",
          },
    );
    // Replace the previous batch: its results have already been seen.
    setUploads(entries);

    // One at a time: each upload is parsed and embedded by the backend.
    for (const [index, file] of files.entries()) {
      const entry = entries[index];
      if (entry.status !== "uploading") continue;
      try {
        const document = await uploadDocument(file);
        onUploaded(document);
        patchUpload(entry.key, {
          status: "done",
          message: `${document.total_chunks} fragmentos indexados`,
        });
      } catch (uploadError) {
        patchUpload(entry.key, { status: "error", message: errorMessage(uploadError) });
      }
    }
  }

  async function handleDelete(id: string) {
    setDeletingId(id);
    setDeleteError(null);
    try {
      await deleteDocument(id);
      onDeleted(id);
    } catch (removeError) {
      setDeleteError(errorMessage(removeError));
    } finally {
      setDeletingId(null);
      setConfirmingId(null);
    }
  }

  return (
    <section
      aria-labelledby="documents-heading"
      className="flex min-h-0 flex-col rounded-2xl border border-border bg-surface"
    >
      <header className="flex items-baseline justify-between gap-2 px-5 pt-5">
        <h2 id="documents-heading" className="text-base font-semibold">
          Documentos
        </h2>
        <span className="text-sm text-muted">
          {documents.length} {documents.length === 1 ? "indexado" : "indexados"}
        </span>
      </header>

      <div className="px-5 pt-4">
        <button
          type="button"
          disabled={disabled || uploading}
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            if (!disabled && !uploading) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            if (!uploading) void handleFiles(event.dataTransfer.files);
          }}
          className={`flex w-full flex-col items-center gap-1.5 rounded-xl border-2 border-dashed px-4 py-6 text-center transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
            dragging
              ? "border-accent bg-accent-soft"
              : "border-border hover:border-accent hover:bg-accent-soft"
          }`}
        >
          {uploading ? (
            <Spinner className="size-6 text-accent" />
          ) : (
            <UploadIcon className="size-6 text-accent" />
          )}
          <span className="text-sm font-medium">
            {uploading ? "Indexando…" : "Arrastra archivos aquí o haz clic"}
          </span>
          <span className="text-xs text-muted">PDF o Markdown (.pdf, .md)</span>
        </button>
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.md"
          multiple
          className="sr-only"
          aria-label="Seleccionar archivos para subir"
          tabIndex={-1}
          onChange={(event) => {
            void handleFiles(event.target.files);
            event.target.value = "";
          }}
        />

        {uploads.length > 0 && (
          <ul className="mt-3 space-y-1.5" aria-live="polite">
            {uploads.map((entry) => (
              <li
                key={entry.key}
                className={`rounded-lg px-3 py-2 text-xs ${
                  entry.status === "error" ? "bg-danger-soft" : "bg-surface-2"
                }`}
              >
                <p className="truncate font-medium" title={entry.name}>
                  {entry.name}
                </p>
                <p
                  className={
                    entry.status === "error"
                      ? "text-danger"
                      : entry.status === "done"
                        ? "text-success"
                        : "text-muted"
                  }
                >
                  {entry.status === "uploading" ? "Subiendo e indexando…" : entry.message}
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-4 flex items-center justify-between gap-2 border-t border-border px-5 pt-4">
        <p className="text-xs text-muted">
          {selectedIds.length === 0
            ? "Las preguntas buscan en todos los documentos."
            : `Las preguntas buscan solo en ${selectedIds.length} ${
                selectedIds.length === 1 ? "documento marcado" : "documentos marcados"
              }.`}
        </p>
        {selectedIds.length > 0 && (
          <button
            type="button"
            onClick={onClearSelection}
            className="shrink-0 rounded text-xs font-medium text-accent hover:underline"
          >
            Quitar filtro
          </button>
        )}
      </div>

      {deleteError && (
        <p role="alert" className="mx-5 mt-3 rounded-lg bg-danger-soft px-3 py-2 text-xs text-danger">
          {deleteError}
        </p>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-3 pt-2">
        {loading ? (
          <p className="flex items-center gap-2 px-2 py-6 text-sm text-muted">
            <Spinner /> Cargando documentos…
          </p>
        ) : error ? (
          <p role="alert" className="px-2 py-6 text-sm text-danger">
            {error}
          </p>
        ) : documents.length === 0 ? (
          <p className="px-2 py-6 text-sm text-muted">
            Aún no hay documentos. Sube un PDF o un Markdown para empezar a preguntar.
          </p>
        ) : (
          <ul className="space-y-1">
            {documents.map((document) => {
              const selected = selectedIds.includes(document.id);
              const confirming = confirmingId === document.id;
              const deleting = deletingId === document.id;
              return (
                <li
                  key={document.id}
                  className={`rounded-xl px-2 py-2 transition-colors ${
                    selected ? "bg-accent-soft" : "hover:bg-surface-2"
                  }`}
                >
                  <div className="flex items-start gap-2">
                    <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5">
                      <input
                        type="checkbox"
                        checked={selected}
                        onChange={() => onToggleSelected(document.id)}
                        className="mt-1 size-4 shrink-0 accent-(--accent)"
                        aria-label={`Limitar las preguntas a ${document.filename}`}
                      />
                      <span className="min-w-0">
                        <span className="flex items-center gap-1.5">
                          <FileIcon className="shrink-0 text-muted" />
                          <span className="truncate text-sm font-medium" title={document.filename}>
                            {document.filename}
                          </span>
                        </span>
                        <span className="mt-0.5 block text-xs text-muted">
                          {document.file_type.toUpperCase()} · {document.total_chunks}{" "}
                          {document.total_chunks === 1 ? "fragmento" : "fragmentos"} ·{" "}
                          {document.total_pages} {document.total_pages === 1 ? "página" : "páginas"}
                        </span>
                      </span>
                    </label>

                    {!confirming && (
                      <button
                        type="button"
                        onClick={() => setConfirmingId(document.id)}
                        disabled={disabled}
                        aria-label={`Eliminar ${document.filename}`}
                        title="Eliminar"
                        className="shrink-0 rounded-lg p-1.5 text-muted hover:bg-danger-soft hover:text-danger disabled:opacity-50"
                      >
                        <TrashIcon />
                      </button>
                    )}
                  </div>

                  {confirming && (
                    <div className="mt-2 flex items-center justify-end gap-2 pl-6">
                      <span className="mr-auto text-xs text-muted">¿Eliminar definitivamente?</span>
                      <button
                        type="button"
                        onClick={() => setConfirmingId(null)}
                        disabled={deleting}
                        className="rounded-lg px-2.5 py-1 text-xs font-medium hover:bg-surface-2"
                      >
                        Cancelar
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDelete(document.id)}
                        disabled={deleting}
                        className="flex items-center gap-1.5 rounded-lg bg-danger px-2.5 py-1 text-xs font-medium text-surface disabled:opacity-60"
                      >
                        {deleting && <Spinner className="size-3" />}
                        Eliminar
                      </button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
