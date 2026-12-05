// Typed client for the DocuMind RAG backend (see backend/app/api/routes).

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1").replace(
  /\/+$/,
  "",
);

export type AiMode = "demo" | "gemini";

export interface DocumentItem {
  id: string;
  filename: string;
  file_type: "pdf" | "md";
  title: string;
  status: string;
  total_pages: number;
  total_chunks: number;
  created_at: string;
}

interface DocumentListResponse {
  documents: DocumentItem[];
  total: number;
}

export interface Citation {
  document_id: string;
  filename: string;
  section_title: string | null;
  page_number: number;
  chunk_index: number;
  excerpt: string;
  similarity_score: number;
}

export interface QueryResponse {
  answer: string;
  citations: Citation[];
  ai_mode: AiMode;
  chunks_retrieved: number;
}

export interface QueryRequest {
  question: string;
  top_k: number;
  document_ids?: string[];
}

export type HealthState =
  | { kind: "checking" }
  | { kind: "online"; aiMode: AiMode }
  | { kind: "degraded"; detail: string }
  | { kind: "offline" };

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** FastAPI errors carry `detail` as a string or as a list of validation issues. */
function extractDetail(body: unknown, fallback: string): string {
  if (typeof body !== "object" || body === null || !("detail" in body)) return fallback;
  const detail = (body as { detail: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) =>
        typeof item === "object" && item !== null && "msg" in item
          ? String((item as { msg: unknown }).msg)
          : "",
      )
      .filter(Boolean);
    if (messages.length > 0) return messages.join("; ");
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError("No se pudo conectar con el backend.", 0);
  }

  if (response.status === 204) return undefined as T;

  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(
      extractDetail(body, `El backend respondió con un error (${response.status}).`),
      response.status,
    );
  }
  return body as T;
}

/** Never throws: any failure is reported as a health state. */
export async function fetchHealth(): Promise<HealthState> {
  try {
    const response = await fetch(`${API_URL}/health`, { cache: "no-store" });
    const body: unknown = await response.json().catch(() => null);
    if (response.ok && typeof body === "object" && body !== null && "ai_mode" in body) {
      const aiMode = (body as { ai_mode: unknown }).ai_mode;
      return { kind: "online", aiMode: aiMode === "gemini" ? "gemini" : "demo" };
    }
    return {
      kind: "degraded",
      detail: extractDetail(body, `El backend respondió con un error (${response.status}).`),
    };
  } catch {
    return { kind: "offline" };
  }
}

export async function listDocuments(): Promise<DocumentItem[]> {
  return (await request<DocumentListResponse>("/documents")).documents;
}

export function uploadDocument(file: File): Promise<DocumentItem> {
  const form = new FormData();
  form.append("file", file);
  return request<DocumentItem>("/documents/upload", { method: "POST", body: form });
}

export function deleteDocument(id: string): Promise<void> {
  return request<void>(`/documents/${id}`, { method: "DELETE" });
}

export function queryDocuments(payload: QueryRequest): Promise<QueryResponse> {
  return request<QueryResponse>("/query", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Ocurrió un error inesperado.";
}
