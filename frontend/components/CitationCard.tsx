import type { Citation } from "@/lib/api";

interface CitationCardProps {
  id: string;
  number: number;
  citation: Citation;
  highlighted: boolean;
}

export function CitationCard({ id, number, citation, highlighted }: CitationCardProps) {
  const percent = Math.round(Math.min(1, Math.max(0, citation.similarity_score)) * 100);

  return (
    <article
      id={id}
      className={`scroll-mt-4 rounded-xl border bg-surface p-3.5 transition-shadow ${
        highlighted ? "border-accent ring-2 ring-accent/30" : "border-border"
      }`}
    >
      <header className="flex items-start gap-2.5">
        <span className="flex size-6 shrink-0 items-center justify-center rounded-md bg-accent-soft text-xs font-semibold text-accent">
          {number}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-mono text-sm font-medium" title={citation.filename}>
            {citation.filename}
          </p>
          <p className="mt-0.5 text-xs text-muted">
            {citation.section_title ? (
              <>
                Sección <span className="font-medium text-fg">«{citation.section_title}»</span>
              </>
            ) : (
              "Sin sección"
            )}
            {" · "}
            <span className="font-medium text-fg">Página {citation.page_number}</span>
            {" · "}fragmento {citation.chunk_index + 1}
          </p>
        </div>
      </header>

      <blockquote className="mt-3 border-l-2 border-accent/50 pl-3 text-sm leading-relaxed">
        {citation.excerpt}
      </blockquote>

      <div className="mt-3 flex items-center gap-2 text-xs text-muted">
        <span>Similitud</span>
        <div
          className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2"
          role="meter"
          aria-label="Puntuación de similitud"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
        >
          <div className="h-full rounded-full bg-accent" style={{ width: `${percent}%` }} />
        </div>
        <span className="w-12 text-right font-mono tabular-nums text-fg">
          {citation.similarity_score.toFixed(2)}
        </span>
      </div>
    </article>
  );
}
