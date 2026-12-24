"""E2E tests for the ingestion worker loop (Session 2B-5).

Covers: claim one job, parse via ``to_thread``, chunk, embed_many via
``to_thread`` before the DB transaction, store_document,
re-store existing docs with 0 chunks / skip when chunks exist,
chunks_created counts chunks, corrupt/empty fail-continue with
aggregated errors + partial/failed job, empty-queue exit, next job.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import tempfile
from pathlib import Path
from uuid import UUID

import pytest
from app.db.models import INSERT_DOCUMENT
from app.db.session import db
from app.services.chunker import ChunkConfig
from app.services.embedder import FakeEmbedder
from app.services.ingest_scanner import IngestScanner
from app.services.ingest_worker import IngestWorker
from pypdf import PdfReader


def make_pdf(text: str) -> bytes:
    """Build a minimal valid PDF whose first page extracts to ``text``."""
    parts = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream"
        % (len(text), f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for part in parts:
        offsets.append(out.tell())
        out.write(f"{len(offsets)} 0 obj\n".encode())
        out.write(part)
        out.write(b"\nendobj\n")
    xref_pos = out.tell()
    out.write(b"xref\n")
    out.write(f"0 {len(offsets) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(offsets) + 1, xref_pos)
    )
    return out.getvalue()


@pytest.fixture
def corpus():
    """Temp corpus: md, txt, pdf(with text), corrupt pdf, empty txt."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "note.txt").write_text("hello txt world\n")
        (root / "readme.md").write_text("# Hello\n\nmarkdown content\n")
        (root / "paper.pdf").write_bytes(make_pdf("Hello PDF World"))
        (root / "broken.pdf").write_bytes(b"%PDF-1.4 not a real pdf garbage")
        (root / "empty.txt").write_text("")
        yield root


@pytest.fixture
def scanner(corpus):
    return IngestScanner(str(corpus))


@pytest.fixture
def worker(corpus):
    return IngestWorker(
        str(corpus),
        embedder=FakeEmbedder(model="fake-model", dim=1024),
        config=ChunkConfig(parent_size=1000, parent_overlap=200, child_size=200, child_overlap=40),
        poll_interval=0.01,
    )


def counts():
    async def _counts(conn):
        p = await conn.execute("SELECT count(*) FROM parents")
        parents = (await p.fetchone())[0]
        c = await conn.execute("SELECT count(*) FROM chunks")
        chunks = (await c.fetchone())[0]
        d = await conn.execute("SELECT count(*) FROM documents")
        documents = (await d.fetchone())[0]
        return documents, parents, chunks

    return _counts


@pytest.mark.asyncio
async def test_worker_processes_md_txt_pdf_skips_corrupt_and_empty(corpus, scanner, worker):
    """md/txt/pdf stored; corrupt and empty fail but job completes (partial)."""
    pdf_text = PdfReader(io.BytesIO(make_pdf("Hello PDF World"))).pages[0].extract_text()
    assert "Hello PDF World" in pdf_text

    job = await scanner.create_ingestion_job(files_total=5)
    assert await worker.run_once() is True

    job = await scanner.get_ingestion_job(job.id)
    assert job.status == "completed"
    assert job.chunks_created == 3  # chunks, not parents
    assert "broken.pdf" in (job.error_message or "")
    assert "empty.txt" in (job.error_message or "")

    async with db.transaction() as conn:
        documents, parents, chunks = await counts()(conn)
    assert documents == 5
    assert parents == 3
    assert chunks == 3


@pytest.mark.asyncio
async def test_worker_restore_seeded_doc_no_chunks(corpus, scanner, worker):
    """Existing document with 0 chunks is re-stored; skip only if chunks exist."""
    text = "seeded document content here for testing re-store."
    sha256 = hashlib.sha256(text.encode()).hexdigest()
    (corpus / "seed.txt").write_text(text)

    # Seed a document row directly (no chunks), then scan same content -> deduped doc, 0 chunks.
    async with db.transaction() as conn:
        res = await conn.execute(
            INSERT_DOCUMENT,
            {
                "path": "seed.txt",
                "sha256": sha256,
                "size_bytes": len(text),
                "modified_at": "2026-01-01T00:00:00+00:00",
            },
        )
        seeded_id = UUID(str((await res.fetchone())[0]))

    job = await scanner.create_ingestion_job(files_total=1)
    assert await worker.run_once() is True

    job = await scanner.get_ingestion_job(job.id)
    assert job.status == "completed"
    assert job.chunks_created == 4  # note.txt, readme.md, paper.pdf, seed.txt

    async with db.transaction() as conn:
        # document still one row, chunks now exist
        r = await conn.execute("SELECT count(*) FROM documents WHERE id = %s", (str(seeded_id),))
        assert (await r.fetchone())[0] == 1
        sql = (
            "SELECT count(*) FROM chunks "
            "WHERE parent_id IN (SELECT id FROM parents WHERE document_id = %s)"
        )
        r = await conn.execute(sql, (str(seeded_id),))
        assert (await r.fetchone())[0] == 1


@pytest.mark.asyncio
async def test_worker_skip_if_chunks_exist(corpus, scanner, worker):
    """Documents that already have chunks are skipped on rerun (no duplicates)."""
    await scanner.create_ingestion_job(files_total=5)
    assert await worker.run_once() is True

    async with db.transaction() as conn:
        _, _, chunks1 = await counts()(conn)

    # Rerun: every doc already has chunks -> skipped, chunks unchanged.
    job2 = await scanner.create_ingestion_job(files_total=5)
    assert await worker.run_once() is True
    job2 = await scanner.get_ingestion_job(job2.id)
    # corrupt/empty files have 0 chunks -> retried and fail again, so job2 is FAILED
    # (no new chunks stored). The key invariant: chunks unchanged.
    assert job2.status == "failed"
    assert job2.chunks_created == 0
    assert job2.error_message is not None

    async with db.transaction() as conn:
        _, _, chunks2 = await counts()(conn)

    assert chunks2 == chunks1


@pytest.mark.asyncio
async def test_worker_empty_queue_exits(scanner, worker):
    """No running jobs -> claim returns None, run_forever returns without hanging."""
    assert await worker.run_once() is False
    await asyncio.wait_for(worker.run_forever(), timeout=5)


@pytest.mark.asyncio
async def test_next_job_after_partial_failure(corpus, scanner, worker):
    """After a partial-failure job, the next job is claimed and runs."""
    # Job 1: good + corrupt -> partial completion with aggregated error.
    job1 = await scanner.create_ingestion_job(files_total=2)
    assert await worker.run_once() is True
    job1 = await scanner.get_ingestion_job(job1.id)
    assert job1.status == "completed"
    assert job1.error_message is not None and "broken.pdf" in job1.error_message

    # Job 2: same corpus, good doc already has chunks (skipped), corrupt retried and fails again.
    job2 = await scanner.create_ingestion_job(files_total=2)
    assert await worker.run_once() is True
    job2 = await scanner.get_ingestion_job(job2.id)
    assert job2.status == "failed"
    assert job2.error_message is not None

    # Both jobs recorded; worker kept going to the next job.
    async with db.transaction() as conn:
        r = await conn.execute("SELECT count(*) FROM ingestion_jobs")
        assert (await r.fetchone())[0] == 2
