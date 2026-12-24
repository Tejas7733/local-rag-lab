"""Tests for SHA-256 deduplication (Session 2A)."""
import tempfile
from pathlib import Path
from uuid import UUID

import pytest
from app.db.models import IngestionStage, IngestionStatus
from app.services.ingest_scanner import IngestScanner


@pytest.fixture
def temp_corpus():
    """Create a temporary corpus directory with test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        corpus_path = Path(tmpdir)

        # Create test files
        file1 = corpus_path / "doc1.txt"
        file1.write_text("This is test document 1. " * 10)

        file2 = corpus_path / "subdir" / "doc2.md"
        file2.parent.mkdir(parents=True)
        file2.write_text("# Test Document 2\n\nContent here. " * 5)

        # Duplicate content file (different path, same content)
        file3 = corpus_path / "duplicate.txt"
        file3.write_text("This is test document 1. " * 10)

        yield corpus_path


@pytest.fixture
def scanner(temp_corpus):
    """Create IngestScanner with temp corpus."""
    return IngestScanner(str(temp_corpus))


@pytest.mark.asyncio
async def test_compute_sha256(scanner):
    """Test SHA-256 computation."""
    file_path = Path(scanner.corpus_path) / "doc1.txt"
    sha256 = await scanner.compute_sha256(file_path)

    assert len(sha256) == 64
    assert all(c in "0123456789abcdef" for c in sha256)


@pytest.mark.asyncio
async def test_upsert_document_new(scanner):
    """Test inserting a new document."""
    file_path = Path(scanner.corpus_path) / "doc1.txt"
    sha256 = await scanner.compute_sha256(file_path)
    size_bytes, modified_at = await scanner.get_file_info(file_path)

    from app.services.ingest_scanner import ScanResult

    scan_result = ScanResult(
        path="doc1.txt",
        sha256=sha256,
        size_bytes=size_bytes,
        modified_at=modified_at,
        is_new=False,
        document_id=UUID(int=0),
    )

    document, _ = await scanner.upsert_document(scan_result)

    assert document.id is not None
    assert document.path == "doc1.txt"
    assert document.sha256 == sha256
    assert document.size_bytes == size_bytes


@pytest.mark.asyncio
async def test_upsert_document_dedupe(scanner):
    """Test deduplication: same SHA-256 returns existing document."""
    file_path = Path(scanner.corpus_path) / "doc1.txt"
    sha256 = await scanner.compute_sha256(file_path)
    size_bytes, modified_at = await scanner.get_file_info(file_path)

    from app.services.ingest_scanner import ScanResult

    scan_result = ScanResult(
        path="doc1.txt",
        sha256=sha256,
        size_bytes=size_bytes,
        modified_at=modified_at,
        is_new=False,
        document_id=UUID(int=0),
    )

    # First insert
    doc1, _ = await scanner.upsert_document(scan_result)
    # Second insert (same SHA-256)
    doc2, _ = await scanner.upsert_document(scan_result)

    # Should be same document
    assert doc1.id == doc2.id
    assert doc1.sha256 == doc2.sha256


@pytest.mark.asyncio
async def test_full_ingestion_deduplication(scanner):
    """Test full ingestion: same file twice = one document, zero duplicate chunks."""
    # First ingestion run
    job1 = await scanner.run_ingestion()

    assert job1.stage == IngestionStage.COMPLETED
    assert job1.status == IngestionStatus.COMPLETED
    assert job1.files_total == 3  # doc1.txt, subdir/doc2.md, duplicate.txt
    assert job1.files_processed == 3
    assert job1.files_deduped == 1  # duplicate.txt has same content as doc1.txt
    assert job1.error_message is None

    # Verify documents in DB: should be 2 unique documents
    from app.db.session import db
    async with db.connection() as conn:
        result = await conn.execute("SELECT count(*) FROM documents")
        row = await result.fetchone()
        assert row[0] == 2

    # Second ingestion run (same files)
    job2 = await scanner.run_ingestion()

    assert job2.stage == IngestionStage.COMPLETED
    assert job2.status == IngestionStatus.COMPLETED
    assert job2.files_total == 3
    assert job2.files_processed == 3
    assert job2.files_deduped == 3  # All 3 files deduplicated

    # Documents count should still be 2
    async with db.connection() as conn:
        result = await conn.execute("SELECT count(*) FROM documents")
        row = await result.fetchone()
        assert row[0] == 2


@pytest.mark.asyncio
async def test_ingestion_job_tracking(scanner):
    """Test ingestion job creation and stage progression."""
    job = await scanner.create_ingestion_job(files_total=3)

    assert job.id is not None
    assert job.stage == IngestionStage.SCANNING
    assert job.status == IngestionStatus.RUNNING
    assert job.files_total == 3
    assert job.files_processed == 0
    assert job.files_deduped == 0
    assert job.chunks_created == 0
    assert job.started_at is not None
    assert job.completed_at is None
    assert job.error_message is None

    # Update job
    updated = await scanner.update_ingestion_job(
        job.id,
        stage=IngestionStage.HASHING,
        files_processed=1,
    )

    assert updated.stage == IngestionStage.HASHING
    assert updated.files_processed == 1

    # Complete job
    completed = await scanner.update_ingestion_job(
        job.id,
        stage=IngestionStage.COMPLETED,
        status=IngestionStatus.COMPLETED,
        files_processed=3,
        completed_at=scanner._datetime_now(),
    )

    assert completed.stage == IngestionStage.COMPLETED
    assert completed.status == IngestionStatus.COMPLETED
    assert completed.completed_at is not None


@pytest.mark.asyncio
async def test_ingestion_job_failure(scanner):
    """Test ingestion job failure tracking."""
    job = await scanner.create_ingestion_job(files_total=1)

    failed = await scanner.update_ingestion_job(
        job.id,
        stage=IngestionStage.FAILED,
        status=IngestionStatus.FAILED,
        error_message="Test error",
    )

    assert failed.stage == IngestionStage.FAILED
    assert failed.status == IngestionStatus.FAILED
    assert failed.error_message == "Test error"


# Helper to access private method for testing
def _datetime_now(self):
    from datetime import datetime
    return datetime.now()


IngestScanner._datetime_now = _datetime_now
