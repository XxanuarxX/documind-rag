from types import SimpleNamespace

import pymupdf
import pytest

from app.core.config import settings
from app.services import embeddings, rag, retriever
from app.services.retriever import RetrievedChunk

GUIDE_MD = """# Guía de DocuMind

Manual general del sistema.

## Instalación

Para instalar las dependencias ejecuta pip install -r requirements.txt dentro del entorno virtual.

## Base de datos

La base de datos PostgreSQL se configura con la variable DATABASE_URL del archivo .env.

## Despliegue

El backend se publica en Render y el frontend en Vercel.
""".encode("utf-8")

COOKING_MD = """# Recetario

## Tortilla

Bate los huevos, agrega las patatas y cocina la tortilla en la sartén.
""".encode("utf-8")


def make_pdf() -> bytes:
    pdf = pymupdf.open()
    for text in (
        "Este manual describe el producto en terminos generales.",
        "La autenticacion utiliza tokens JWT firmados que caducan en 30 minutos.",
    ):
        pdf.new_page().insert_textbox(pymupdf.Rect(72, 72, 520, 770), text, fontsize=11)
    pdf.set_toc([[1, "Introduccion", 1], [1, "Seguridad", 2]])
    data = pdf.tobytes()
    pdf.close()
    return data


async def upload(client, filename: str, data: bytes) -> str:
    response = await client.post(
        "/api/v1/documents/upload",
        files={"file": (filename, data, "application/octet-stream")},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def ask(client, **payload):
    response = await client.post("/api/v1/query", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


# --------------------------------------------------------------- retriever


@pytest.mark.anyio
async def test_retrieval_ranks_by_similarity(client, session_factory):
    await upload(client, "guia.md", GUIDE_MD)
    await upload(client, "recetas.md", COOKING_MD)

    async with session_factory() as session:
        chunks = await retriever.retrieve(
            session, "¿Cómo configuro la base de datos PostgreSQL?", top_k=10
        )

    assert chunks, "expected at least one relevant chunk"
    assert chunks[0].filename == "guia.md"
    assert chunks[0].section_title == "Base de datos"
    similarities = [c.similarity for c in chunks]
    assert similarities == sorted(similarities, reverse=True)
    assert 0 < similarities[0] <= 1
    # Unrelated content is never returned.
    assert all(c.filename != "recetas.md" for c in chunks)


@pytest.mark.anyio
async def test_retrieval_respects_top_k(client, session_factory):
    await upload(client, "guia.md", GUIDE_MD)
    question = "instalar dependencias, base de datos y despliegue del backend en Render"

    async with session_factory() as session:
        assert len(await retriever.retrieve(session, question, top_k=10)) == 3
        top_two = await retriever.retrieve(session, question, top_k=2)
    assert len(top_two) == 2


@pytest.mark.anyio
async def test_retrieval_filters_by_document_ids(client, session_factory):
    first_id = await upload(client, "guia.md", GUIDE_MD)
    second_id = await upload(client, "copia.md", GUIDE_MD)
    question = "variable DATABASE_URL de la base de datos"

    both = await ask(client, question=question, top_k=10)
    assert {c["document_id"] for c in both["citations"]} == {first_id, second_id}

    only_second = await ask(client, question=question, top_k=10, document_ids=[second_id])
    assert only_second["citations"]
    assert {c["document_id"] for c in only_second["citations"]} == {second_id}
    assert {c["filename"] for c in only_second["citations"]} == {"copia.md"}

    # An empty list means "no filter".
    unfiltered = await ask(client, question=question, top_k=10, document_ids=[])
    assert len(unfiltered["citations"]) == len(both["citations"])


@pytest.mark.anyio
async def test_min_similarity_threshold_discards_weak_matches(client, session_factory, monkeypatch):
    await upload(client, "guia.md", GUIDE_MD)
    monkeypatch.setattr(settings, "MIN_SIMILARITY", 0.999)

    async with session_factory() as session:
        assert await retriever.retrieve(session, "base de datos PostgreSQL") == []


# --------------------------------------------------------------------- rag


@pytest.mark.anyio
async def test_demo_answer_has_exact_citations(client):
    document_id = await upload(client, "manual.pdf", make_pdf())

    body = await ask(client, question="¿Cuánto tiempo duran los tokens JWT?")

    assert body["ai_mode"] == "demo"
    assert body["chunks_retrieved"] == len(body["citations"]) >= 1
    top = body["citations"][0]
    assert top["document_id"] == document_id
    assert top["filename"] == "manual.pdf"
    assert top["section_title"] == "Seguridad"
    assert top["page_number"] == 2
    assert top["chunk_index"] == 1
    assert "30 minutos" in top["excerpt"]
    assert 0 < top["similarity_score"] <= 1
    # The answer is built only from the retrieved text and names its source.
    assert top["excerpt"] in body["answer"]
    assert '[1] manual.pdf, sección "Seguridad", página 2' in body["answer"]


@pytest.mark.anyio
async def test_demo_answer_is_deterministic(client):
    await upload(client, "guia.md", GUIDE_MD)
    payload = {"question": "¿Dónde se despliega el backend?", "top_k": 3}

    assert await ask(client, **payload) == await ask(client, **payload)


@pytest.mark.anyio
async def test_query_without_indexed_documents(client):
    body = await ask(client, question="¿Cómo instalo el proyecto?")

    assert body == {
        "answer": rag.NO_DOCUMENTS_ANSWER,
        "citations": [],
        "ai_mode": "demo",
        "chunks_retrieved": 0,
    }


@pytest.mark.anyio
async def test_query_without_relevant_chunks(client):
    await upload(client, "guia.md", GUIDE_MD)

    body = await ask(client, question="¿Cuál es la receta del gazpacho andaluz?")

    assert body["answer"] == rag.NO_ANSWER
    assert body["citations"] == []
    assert body["chunks_retrieved"] == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"question": ""},
        {"question": "   \n  "},
        {},
        {"question": "hola", "top_k": 0},
        {"question": "hola", "top_k": 16},
        {"question": "hola", "document_ids": ["no-es-uuid"]},
        {"question": "x" * 2001},
    ],
)
@pytest.mark.anyio
async def test_query_rejects_invalid_requests(client, payload):
    response = await client.post("/api/v1/query", json=payload)
    assert response.status_code == 422


def test_excerpt_starts_at_most_relevant_sentence():
    content = (
        "## Seguridad\n\nEl sistema registra cada acceso. "
        "Los tokens JWT caducan en 30 minutos. Despues hay que renovarlos."
    )
    excerpt = rag.build_excerpt(content, "¿Cuándo caducan los tokens?")

    assert excerpt.startswith("Los tokens JWT caducan en 30 minutos.")
    assert "## Seguridad" not in excerpt
    assert len(rag.build_excerpt("palabra " * 200, "nada")) <= rag.EXCERPT_MAX_CHARS


def test_prompt_is_strictly_grounded():
    chunk = RetrievedChunk(
        document_id="00000000-0000-0000-0000-000000000000",
        filename="manual.pdf",
        chunk_index=3,
        page_number=7,
        section_title="Seguridad",
        content="Los tokens caducan en 30 minutos.",
        similarity=0.9,
    )
    prompt = rag.build_prompt("¿Cuándo caducan?", [chunk])

    assert "[1] file: manual.pdf | section: Seguridad | page: 7" in prompt
    assert "Los tokens caducan en 30 minutos." in prompt
    assert prompt.endswith("QUESTION: ¿Cuándo caducan?")
    assert "ONLY" in rag.SYSTEM_PROMPT
    assert rag.NO_ANSWER in rag.SYSTEM_PROMPT


def _fake_gemini(answer: str, calls: list):
    async def embed_content(*, model, contents, config):
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=embeddings.demo_embedding(text)) for text in contents
            ]
        )

    async def generate_content(*, model, contents, config):
        calls.append({"model": model, "contents": contents, "config": config})
        return SimpleNamespace(text=answer)

    return SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                embed_content=embed_content, generate_content=generate_content
            )
        )
    )


@pytest.mark.anyio
async def test_gemini_mode_generates_from_retrieved_context(client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(
        embeddings, "_client", _fake_gemini("Se configura con DATABASE_URL [1].", calls)
    )
    await upload(client, "guia.md", GUIDE_MD)

    body = await ask(client, question="¿Cómo se configura la base de datos?", top_k=2)

    assert body["ai_mode"] == "gemini"
    assert body["answer"] == "Se configura con DATABASE_URL [1]."
    assert body["chunks_retrieved"] == len(body["citations"]) == 2
    assert body["citations"][0]["section_title"] == "Base de datos"

    assert len(calls) == 1
    assert calls[0]["model"] == settings.GENERATION_MODEL
    assert calls[0]["config"].system_instruction == rag.SYSTEM_PROMPT
    assert "DATABASE_URL" in calls[0]["contents"]
    assert "[1] file: guia.md | section: Base de datos | page: 1" in calls[0]["contents"]


@pytest.mark.anyio
async def test_gemini_mode_skips_generation_without_documents(client, monkeypatch):
    calls: list = []
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(embeddings, "_client", _fake_gemini("no deberia usarse", calls))

    body = await ask(client, question="¿Hay algo indexado?")

    assert body["answer"] == rag.NO_DOCUMENTS_ANSWER
    assert body["ai_mode"] == "gemini"
    assert calls == []


@pytest.mark.anyio
async def test_gemini_failure_returns_502(client, monkeypatch):
    async def failing_generate(**_):
        raise RuntimeError("quota exceeded")

    fake = _fake_gemini("", [])
    fake.aio.models.generate_content = failing_generate
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(embeddings, "_client", fake)
    await upload(client, "guia.md", GUIDE_MD)

    response = await client.post(
        "/api/v1/query", json={"question": "¿Cómo se configura la base de datos?"}
    )

    assert response.status_code == 502
    assert "quota exceeded" in response.json()["detail"]
