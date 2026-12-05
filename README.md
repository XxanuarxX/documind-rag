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
└── frontend/                # Next.js 15 (App Router) + TypeScript + Tailwind CSS
    ├── app/                 # Layout, estilos y página principal
    ├── components/          # Estado, panel de documentos, chat y citas
    └── lib/api.ts           # Cliente tipado de la API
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

## Puesta en marcha del frontend (Windows PowerShell)

Requiere Node.js 18.18 o superior y el backend en ejecución en el puerto 8000.

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local   # opcional: solo si el backend no está en http://localhost:8000/api/v1
npm run dev
```

Abre <http://localhost:3000>. El backend solo acepta peticiones de los orígenes de `CORS_ORIGINS` (por defecto `http://localhost:3000`), así que usa ese puerto o añade el tuyo en `backend/.env`.

Compilación de producción: `npm run build` y luego `npm run start`.

## Modo Demo

Si `GEMINI_API_KEY` está vacía, el sistema no falla: usa embeddings deterministas (768 dimensiones) y respuestas extractivas con citas, indicando `"mode": "demo"`.

## Estado del proyecto

- [x] **Fase 1:** estructura del monorepo, backend base y conexión async con pgvector en Neon.
- [x] **Fase 2:** ingesta de documentos (PDF/Markdown), chunking con solapamiento, embeddings (Gemini o Modo Demo) y endpoints CRUD.
- [x] **Fase 3:** búsqueda semántica con pgvector (coseno) y consultas RAG con citas exactas.
- [x] **Fase 4:** interfaz web (estado del backend, gestión de documentos y chat RAG con citas).
- [ ] Fases siguientes: despliegue en Render y Vercel.

## API (v1)

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/api/v1/health` | Estado de la base de datos, pgvector y modo de IA |
| `POST` | `/api/v1/documents/upload` | Sube e indexa un `.pdf` o `.md` (campo multipart `file`) |
| `GET` | `/api/v1/documents` | Lista los documentos indexados |
| `GET` | `/api/v1/documents/{id}` | Detalle del documento con sus chunks |
| `DELETE` | `/api/v1/documents/{id}` | Elimina el documento y sus chunks |
| `POST` | `/api/v1/query` | Pregunta sobre los documentos; devuelve respuesta y citas |

### Consultas (`POST /api/v1/query`)

Cuerpo JSON: `question` (obligatoria), `top_k` (1–15, por defecto 5) y `document_ids` (opcional, limita la búsqueda a esos documentos).

```powershell
curl.exe -X POST http://localhost:8000/api/v1/query -H "Content-Type: application/json" -d '{\"question\": \"Como configuro la base de datos?\", \"top_k\": 3}'
```

La respuesta incluye `answer`, `citations` (archivo, sección, página, extracto y similitud), `ai_mode` y `chunks_retrieved`. La cita `[n]` de la respuesta corresponde al elemento `n` de `citations`. Si no hay documentos indexados o ningún fragmento es relevante, responde `200` con un mensaje que lo indica y `citations` vacío.

Tests (no requieren conexión a Neon): `.\venv\Scripts\python.exe -m pytest -q`
