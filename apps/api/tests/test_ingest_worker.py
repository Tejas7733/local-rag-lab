"""E2E tests for the ingestion worker loop (Session 2B-5).

Covers: claim one job, parse via ``to_thread``, chunk, RealEmbedder-compatible
embedder, store_document, empty text=fail, corrupt=fail continue, empty queue
exit, plus md/txt/pdf + corrupt + rerun-no-duplicate.
"""
from __future__ import annotations

import asyncio
import io
import tempfile
from pathlib import Path

import pytest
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
    """Worker with a deterministic embedder (no model download)."""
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
    """md/txt/pdf are stored; corrupt and empty files fail but the job completes."""
    # Sanity: the synthetic PDF really extracts text.
    pdf_text = PdfReader(io.BytesIO(make_pdf("Hello PDF World"))).pages[0].extract_text()
    assert "Hello PDF World" in pdf_text

    job = await scanner.create_ingestion_job(files_total=5)
    assert job.status == "running"

    processed = await worker.run_once()
    assert processed is True  # claimed and ran a job

    job = await scanner.get_ingestion_job(job.id)
    assert job.status == "completed"
    assert job.chunks_created > 0

    async with db.transaction() as conn:
        documents, parents, chunks = await counts()(conn)
    # 5 files scanned (incl. corrupt + empty), 3 stored (md/txt/pdf).
    assert documents == 5
    assert parents == 3  # one parent per stored doc (text < parent_size)
    assert chunks == 3   # one child per short parent


@pytest.mark.asyncio
async def test_worker_rerun_no_duplicate(corpus, scanner, worker):
    """Running the worker twice stores parents/chunks exactly once."""
    await scanner.create_ingestion_job(files_total=5)
    await worker.run_once()

    async with db.transaction() as conn:
        _, parents1, chunks1 = await counts()(conn)

    # Rerun: every file dedupes, nothing re-stored.
    job2 = await scanner.create_ingestion_job(files_total=5)
    await worker.run_once()
    job2 = await scanner.get_ingestion_job(job2.id)
    assert job2.status == "completed"

    async with db.transaction() as conn:
        _, parents2, chunks2 = await counts()(conn)

    assert parents2 == parents1
    assert chunks2 == chunks1


@pytest.mark.asyncio
async def test_worker_empty_queue_exits(scanner, worker):
    """With no running jobs, claim returns None and the loop exits."""
    assert await worker.run_once() is False
    # run_forever should return without hanging.
    await asyncio.wait_for(worker.run_forever(), timeout=5)
