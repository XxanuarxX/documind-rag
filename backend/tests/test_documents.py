import math
import uuid
from types import SimpleNamespace

import pymupdf
import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.errors import (
    CorruptDocumentError,
    EmbeddingError,
    EmptyDocumentError,
    UnsupportedFileTypeError,
)
from app.models import DocumentChunk
from app.services import embeddings
from app.services.chunker import chunk_blocks, split_text
from app.services.parser import ParsedBlock, parse_document

MARKDOWN = """# Guía de Instalación

Texto introductorio de la guía.

## Requisitos

Necesitas Python 3.11 y una base de datos PostgreSQL con pgvector.

```bash
# esto es un comentario, no un encabezado
pip install -r requirements.txt
```

### Variables de entorno

Configura DATABASE_URL en el archivo .env antes de iniciar.
""".encode("utf-8")


def make_pdf(pages: list[str], toc: list[list] | None = None, title: str = "") -> bytes:
    pdf = pymupdf.open()
    for text in pages:
        page = pdf.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(72, 72, 520, 770), text, fontsize=11)
    if toc:
        pdf.set_toc(toc)
    if title:
        pdf.set_metadata({"title": title})
    data = pdf.tobytes()
    pdf.close()
    return data


# ------------------------------------------------------------------ parser


def test_parse_markdown_keeps_section_titles():
    parsed = parse_document("guia.md", MARKDOWN)

    assert parsed.file_type == "md"
    assert parsed.title == "Guía de Instalación"
    assert parsed.total_pages == 1
    assert [b.section_title for b in parsed.blocks] == [
        "Guía de Instalación",
        "Requisitos",
        "Variables de entorno",
    ]
    assert all(b.page_number == 1 for b in parsed.blocks)

    requisitos = parsed.blocks[1].text
    assert requisitos.startswith("## Requisitos")
    # A '#' comment inside a fenced code block is not a heading.
    assert "# esto es un comentario" in requisitos
    assert "DATABASE_URL" in parsed.blocks[2].text


def test_parse_plain_text_without_headings():
    parsed = parse_document("notas.txt", b"Solo texto plano.\nSegunda linea.")

    assert parsed.title == "notas"
    assert len(parsed.blocks) == 1
    assert parsed.blocks[0].section_title is None


def test_parse_pdf_keeps_page_numbers_and_sections():
    data = make_pdf(
        ["Contenido de la primera pagina.", "Contenido de la segunda pagina.", ""],
        toc=[[1, "Introduccion", 1], [1, "Configuracion", 2]],
        title="Manual Tecnico",
    )
    parsed = parse_document("manual.pdf", data)

    assert parsed.file_type == "pdf"
    assert parsed.title == "Manual Tecnico"
    assert parsed.total_pages == 3
    # The blank third page produces no block.
    assert [(b.page_number, b.section_title) for b in parsed.blocks] == [
        (1, "Introduccion"),
        (2, "Configuracion"),
    ]
    assert "primera pagina" in parsed.blocks[0].text
    assert "segunda pagina" in parsed.blocks[1].text


def test_parse_pdf_without_outline_uses_filename_as_title():
    parsed = parse_document("reporte.pdf", make_pdf(["Hola mundo."]))

    assert parsed.title == "reporte"
    assert parsed.blocks[0].section_title is None


@pytest.mark.parametrize(
    ("filename", "data", "error"),
    [
        ("vacio.md", b"", EmptyDocumentError),
        ("espacios.md", b"  \n\n  ", EmptyDocumentError),
        ("solo_titulos.md", b"# Titulo\n\n## Otro\n", EmptyDocumentError),
        ("sin_texto.pdf", None, EmptyDocumentError),
        ("roto.pdf", b"%PDF-1.7 this is not really a pdf", CorruptDocumentError),
        ("binario.md", b"abc\x00\x01\x02def", CorruptDocumentError),
        ("imagen.png", b"\x89PNG....", UnsupportedFileTypeError),
        ("sin_extension", b"hola", UnsupportedFileTypeError),
    ],
)
def test_parse_rejects_invalid_files(filename, data, error):
    if data is None:
        data = make_pdf([""])
    with pytest.raises(error):
        parse_document(filename, data)


# ----------------------------------------------------------------- chunker


def test_split_text_respects_size_and_overlaps():
    words = [f"palabra{i}" for i in range(400)]
    text = " ".join(words)
    pieces = split_text(text, chunk_size=300, overlap=60)

    assert len(pieces) > 1
    assert all(len(p) <= 300 for p in pieces)
    # No piece starts or ends in the middle of a word.
    assert all(set(p.split()) <= set(words) for p in pieces)
    # Consecutive pieces share text, and nothing is lost.
    for previous, current in zip(pieces, pieces[1:]):
        assert current.split()[0] in previous.split()
    assert {w for p in pieces for w in p.split()} == set(words)


def test_split_text_short_text_is_single_chunk():
    assert split_text("  Texto corto.  ", chunk_size=100, overlap=10) == ["Texto corto."]
    assert split_text("   ", chunk_size=100, overlap=10) == []


def test_split_text_validates_parameters():
    with pytest.raises(ValueError):
        split_text("texto", chunk_size=100, overlap=50)
    with pytest.raises(ValueError):
        split_text("texto", chunk_size=0, overlap=0)


def test_chunk_blocks_preserves_citation_metadata():
    blocks = [
        ParsedBlock(text="Parrafo uno. " * 60, page_number=1, section_title="Intro"),
        ParsedBlock(text="Parrafo dos. " * 60, page_number=4, section_title="Uso"),
        ParsedBlock(text="Corto.", page_number=5, section_title=None),
    ]
    chunks = chunk_blocks(blocks, chunk_size=200, overlap=40)

    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert {(c.page_number, c.section_title) for c in chunks} == {
        (1, "Intro"),
        (4, "Uso"),
        (5, None),
    }
    # Chunks never mix content from different blocks.
    for chunk in chunks:
        if chunk.page_number == 1:
            assert "dos" not in chunk.content
        if chunk.page_number == 4:
            assert "uno" not in chunk.content
    assert chunks[-1].content == "Corto."


# -------------------------------------------------------------- embeddings


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


@pytest.mark.anyio
async def test_demo_embeddings_are_768_normalized_and_deterministic():
    assert settings.is_demo_mode
    texts = ["Configura la base de datos PostgreSQL.", "", "¿¡...!?"]
    first = await embeddings.embed_texts(texts)
    second = await embeddings.embed_texts(texts)

    assert first == second
    for vector in first:
        assert len(vector) == 768
        assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0, abs_tol=1e-9)


def test_demo_embeddings_rank_related_text_higher():
    query = embeddings.demo_embedding("¿Cómo configuro la base de datos?")
    related = embeddings.demo_embedding("Para configurar la base de datos edita DATABASE_URL.")
    unrelated = embeddings.demo_embedding("El gato duerme sobre el sofá azul.")

    assert _cosine(query, related) > _cosine(query, unrelated)


@pytest.mark.anyio
async def test_gemini_mode_batches_and_normalizes(monkeypatch):
    calls: list[int] = []

    async def fake_embed_content(*, model, contents, config):
        assert model == settings.EMBEDDING_MODEL
        assert config.output_dimensionality == 768
        calls.append(len(contents))
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[2.0] * 768) for _ in contents]
        )

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(embed_content=fake_embed_content))
    )
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(embeddings, "_client", fake_client)

    vectors = await embeddings.embed_texts([f"texto {i}" for i in range(130)])

    assert calls == [100, 30]
    assert len(vectors) == 130
    assert math.isclose(sum(v * v for v in vectors[0]), 1.0, abs_tol=1e-9)


@pytest.mark.anyio
async def test_gemini_mode_rejects_wrong_dimension(monkeypatch):
    async def fake_embed_content(*, model, contents, config):
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0] * 3072)])

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(embed_content=fake_embed_content))
    )
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(embeddings, "_client", fake_client)

    with pytest.raises(EmbeddingError):
        await embeddings.embed_texts(["hola"])


# --------------------------------------------------------------- endpoints


async def _count_chunks(session_factory) -> int:
    async with session_factory() as session:
        return (
            await session.execute(select(func.count()).select_from(DocumentChunk))
        ).scalar_one()


@pytest.mark.anyio
async def test_document_lifecycle_markdown(client, session_factory):
    # Upload
    response = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("guia.md", MARKDOWN, "text/markdown")},
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["filename"] == "guia.md"
    assert created["file_type"] == "md"
    assert created["title"] == "Guía de Instalación"
    assert created["status"] == "indexed"
    assert created["total_chunks"] == 3
    assert created["created_at"]
    document_id = created["id"]

    # List
    response = await client.get("/api/v1/documents")
    assert response.status_code == 200
    listing = response.json()
    assert listing["total"] == 1
    assert listing["documents"][0]["id"] == document_id

    # Detail
    response = await client.get(f"/api/v1/documents/{document_id}")
    assert response.status_code == 200
    detail = response.json()
    assert detail["total_chunks"] == len(detail["chunks"]) == 3
    assert [c["chunk_index"] for c in detail["chunks"]] == [0, 1, 2]
    assert [c["section_title"] for c in detail["chunks"]] == [
        "Guía de Instalación",
        "Requisitos",
        "Variables de entorno",
    ]
    assert all(c["page_number"] == 1 and c["content"] for c in detail["chunks"])
    assert "embedding" not in detail["chunks"][0]

    # Stored embeddings have the contract dimension.
    async with session_factory() as session:
        chunk = (await session.execute(select(DocumentChunk).limit(1))).scalar_one()
        assert len(chunk.embedding) == 768

    # Delete (chunks go with it)
    response = await client.delete(f"/api/v1/documents/{document_id}")
    assert response.status_code == 204
    assert await _count_chunks(session_factory) == 0
    assert (await client.get(f"/api/v1/documents/{document_id}")).status_code == 404
    assert (await client.get("/api/v1/documents")).json() == {"documents": [], "total": 0}


@pytest.mark.anyio
async def test_upload_pdf_keeps_page_numbers(client):
    data = make_pdf(
        ["Primera pagina del manual.", "Segunda pagina del manual."],
        toc=[[1, "Inicio", 1], [1, "Detalles", 2]],
    )
    response = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("manual.pdf", data, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["file_type"] == "pdf"
    assert body["total_pages"] == 2

    detail = (await client.get(f"/api/v1/documents/{body['id']}")).json()
    assert [(c["page_number"], c["section_title"]) for c in detail["chunks"]] == [
        (1, "Inicio"),
        (2, "Detalles"),
    ]


@pytest.mark.parametrize(
    ("filename", "data", "status_code"),
    [
        ("malware.exe", b"MZ\x90\x00", 415),
        ("notas.txt", b"texto plano", 415),
        ("vacio.md", b"", 422),
        ("roto.pdf", b"not a pdf at all", 422),
    ],
)
@pytest.mark.anyio
async def test_upload_rejects_invalid_files(client, session_factory, filename, data, status_code):
    response = await client.post(
        "/api/v1/documents/upload",
        files={"file": (filename, data, "application/octet-stream")},
    )
    assert response.status_code == status_code
    assert response.json()["detail"]
    assert await _count_chunks(session_factory) == 0
    assert (await client.get("/api/v1/documents")).json()["total"] == 0


@pytest.mark.anyio
async def test_upload_rejects_oversized_file(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 0)
    response = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("grande.md", b"# Titulo\n\ncontenido", "text/markdown")},
    )
    assert response.status_code == 413


@pytest.mark.anyio
async def test_unknown_and_malformed_ids(client):
    missing = uuid.uuid4()
    assert (await client.get(f"/api/v1/documents/{missing}")).status_code == 404
    assert (await client.delete(f"/api/v1/documents/{missing}")).status_code == 404
    assert (await client.get("/api/v1/documents/no-es-un-uuid")).status_code == 422
