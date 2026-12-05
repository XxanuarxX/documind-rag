import type { HealthState } from "@/lib/api";

interface BadgeView {
  label: string;
  detail: string;
  dot: string;
}

function describe(health: HealthState): BadgeView {
  switch (health.kind) {
    case "online":
      return health.aiMode === "gemini"
        ? {
            label: "Conectado · Gemini",
            detail: "Embeddings y respuestas generados con Gemini.",
            dot: "bg-success",
          }
        : {
            label: "Conectado · Modo demo",
            detail:
              "Sin GEMINI_API_KEY: embeddings deterministas y respuestas extractivas, sin modelo generativo.",
            dot: "bg-success",
          };
    case "degraded":
      return { label: "Backend con errores", detail: health.detail, dot: "bg-warning" };
    case "offline":
      return {
        label: "Sin conexión",
        detail: "No se pudo contactar con el backend. ¿Está Uvicorn en ejecución?",
        dot: "bg-danger",
      };
    case "checking":
      return {
        label: "Comprobando…",
        detail: "Consultando /api/v1/health",
        dot: "bg-muted animate-pulse",
      };
  }
}

export function StatusBadge({ health }: { health: HealthState }) {
  const view = describe(health);
  return (
    <div
      role="status"
      title={view.detail}
      className="flex items-center gap-2 rounded-full border border-border bg-surface px-3 py-1.5 text-sm font-medium"
    >
      <span className={`size-2 shrink-0 rounded-full ${view.dot}`} aria-hidden="true" />
      <span className="whitespace-nowrap">{view.label}</span>
    </div>
  );
}
