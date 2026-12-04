# CLAUDE.md — Contrato de Arquitectura y Reglas de Desarrollo (DocuMind RAG)

## 1. Visión del Proyecto
**DocuMind RAG** es un buscador semántico y asistente de documentación técnica (PDF y Markdown) que responde preguntas exclusivamente con base en los documentos indexados, devolviendo citas exactas de **archivo, sección y número de página**.

## 2. Stack Tecnológico y Restricciones Obligatorias
- **Entorno local:** Cero Docker, cero bases de datos locales. Todo se ejecuta con Python 3 (venv), Node.js y servicios en la nube.
- **Base de datos:** PostgreSQL serverless en **Neon.tech** con extensión `pgvector`.
- **Backend (`/backend`):**
  - Python 3.11+, FastAPI, Uvicorn.
  - SQLAlchemy 2.0 (modo estrictamente asíncrono) + `asyncpg` + `pgvector` (`Vector`).
  - Extracción de documentos: `pymupdf` (`fitz`) para PDF y parsing nativo para Markdown (`.md`).
  - IA / Embeddings: `google-genai` (SDK oficial de Gemini API) con fallback automático a **Modo Demo Determinista** cuando `GEMINI_API_KEY` esté vacía o no configurada.
  - Despliegue objetivo: **Render** (Web Service gratuito).
- **Frontend (`/frontend`):**
  - Next.js 15 (App Router), TypeScript estricto, Tailwind CSS.
  - Despliegue objetivo: **Vercel** (plan gratuito).

## 3. Reglas de Arquitectura y Calidad de Código
1. **Arquitectura por capas en Backend:**
   - `app/core/`: Configuración (`pydantic-settings`), conexión async a DB (`database.py`) y manejo de errores.
   - `app/models/`: Modelos SQLAlchemy (`Document`, `DocumentChunk`).
   - `app/schemas/`: Esquemas Pydantic v2 para request/response.
   - `app/services/`: Lógica de negocio aislada (ingesta/chunking, embeddings, búsqueda vectorial, generación RAG).
   - `app/api/routes/`: Endpoints REST limpios y delgados.
2. **Dimensiones Vectoriales Consistentes:**
   - Usar dimensión fija de **768** (`Vector(768)`), compatible tanto con `text-embedding-004` / `gemini-embedding-001` (output_dimensionality=768) como con el vectorizador determinista del Modo Demo.
3. **Resiliencia en Neon.tech (Serverless):**
   - Configurar el engine async con `pool_pre_ping=True` y `pool_recycle=300` para evitar errores de conexión cerrada tras suspensión por inactividad en Neon.
   - Asegurar compatibilidad SSL con `asyncpg` (manejar `sslmode=require` limpiando query params incompatibles y pasando `ssl="require"` en `connect_args` si aplica).
4. **Modo Demo Automático:**
   - Si `GEMINI_API_KEY` no está definida, el sistema NO debe fallar. Debe generar embeddings deterministas basados en hashing/TF-IDF ligero (768 dims normalizados) y construir respuestas extractivas fundamentadas con las citas exactas de los chunks recuperados, indicando claramente en la respuesta `"mode": "demo"`.
5. **Convenciones:**
   - Código, variables y comentarios técnicos en inglés; textos de interfaz y documentación en español (o bilingüe claro).
   - Nunca exponer `.env` ni llaves reales en el repositorio. Mantener `.env.example` siempre actualizado.

## 4. Flujo de Trabajo con el Desarrollador
- Construir de forma incremental por fases.
- Antes de dar por terminada cualquier tarea, incluir comandos de verificación ejecutables en terminal (`pytest`, `curl` o scripts de prueba) para validar el funcionamiento real.