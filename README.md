# DocuMind RAG

Buscador semántico y asistente de documentación técnica (PDF y Markdown). Responde preguntas **exclusivamente** con base en los documentos indexados y devuelve citas exactas de **archivo, sección y número de página**.

## Arquitectura

```
documind-rag/
├── backend/                 # API FastAPI (Python 3.11+)
│   ├── app/
│   │   ├── core/            # Configuración, conexión async a DB, errores
│   │   ├── models/          # Modelos SQLAlchemy (Document, DocumentChunk)
│   │   ├── schemas/         # Esquemas Pydantic v2
│   │   ├── services/        # Ingesta, embeddings, búsqueda vectorial, RAG
│   │   ├── api/routes/      # Endpoints REST
│   │   └── main.py          # Aplicación FastAPI
│   ├── scripts/init_db.py   # Crea la extensión pgvector y las tablas
│   └── tests/
└── frontend/                # Next.js 15 (fases posteriores)
```

Flujo RAG: **ingesta** (PDF/Markdown → chunks con página y sección) → **embeddings** (768 dimensiones) → **búsqueda vectorial** en pgvector → **respuesta fundamentada** con citas.

## Stack

| Capa | Tecnología |
|------|------------|
| Base de datos | PostgreSQL serverless en [Neon.tech](https://neon.tech) + `pgvector` |
| Backend | FastAPI, Uvicorn, SQLAlchemy 2.0 async, `asyncpg` |
| Extracción | `pymupdf` (PDF) y parsing nativo de Markdown |
| IA | `google-genai` (Gemini API) con **Modo Demo determinista** si no hay `GEMINI_API_KEY` |
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind CSS |
| Despliegue | Render (backend) y Vercel (frontend) |

Sin Docker y sin bases de datos locales: solo Python (venv), Node.js y servicios en la nube.

## Puesta en marcha del backend (Windows PowerShell)

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # luego edita DATABASE_URL con tu cadena de Neon
python scripts/init_db.py
uvicorn app.main:app --reload --port 8000
```

Verificación:

```powershell
curl.exe http://localhost:8000/api/v1/health
```

Respuesta esperada:

```json
{"status": "ok", "database": "connected", "pgvector_enabled": true, "ai_mode": "demo"}
```

## Modo Demo

Si `GEMINI_API_KEY` está vacía, el sistema no falla: usa embeddings deterministas (768 dimensiones) y respuestas extractivas con citas, indicando `"mode": "demo"`.

## Estado del proyecto

- [x] **Fase 1:** estructura del monorepo, backend base y conexión async con pgvector en Neon.
- [ ] Fases siguientes: ingesta, embeddings, búsqueda, generación RAG y frontend.
