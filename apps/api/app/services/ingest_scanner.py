"""File scanner and SHA-256 deduplication service (Session 2A)."""
import hashlib
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.db.models import (
    GET_DOCUMENT_BY_SHA256,
    INSERT_DOCUMENT,
    INSERT_INGESTION_JOB,
    UPDATE_INGESTION_JOB,
    Document,
    IngestionJob,
    IngestionStage,
    IngestionStatus,
)
from app.db.session import db


@dataclass
class ScanResult:
    """Result of scanning a single file."""

    path: str
    sha256: str
    size_bytes: int
    modified_at: datetime
    is_new: bool  # True if document was inserted, False if deduplicated
    document_id: UUID


class IngestScanner:
    """Scans corpus path, computes SHA-256, and manages document deduplication."""

    def __init__(self, corpus_path: str) -> None:
        self.corpus_path = Path(corpus_path).resolve()

    async def compute_sha256(self, file_path: Path) -> str:
        """Compute SHA-256 hash of a file."""
        sha256 = hashlib.sha256()
        # Read in chunks to handle large files
        with file_path.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    async def get_file_info(self, file_path: Path) -> tuple[int, datetime]:
        """Get file size and modification time."""
        stat = file_path.stat()
        return stat.st_size, datetime.fromtimestamp(stat.st_mtime, tz=UTC)

    async def upsert_document(self, scan_result: ScanResult) -> tuple[Document, bool]:
        """Insert or update document by SHA-256, return document and is_new flag."""
        async with db.transaction() as conn:
            result = await conn.execute(
                INSERT_DOCUMENT,
                {
                    "path": scan_result.path,
                    "sha256": scan_result.sha256,
                    "size_bytes": scan_result.size_bytes,
                    "modified_at": scan_result.modified_at,
                },
            )
            row = await result.fetchone()
            doc_id = row[0]
            is_new = row[1]

            # Fetch full document
            doc_result = await conn.execute(GET_DOCUMENT_BY_SHA256, (scan_result.sha256,))
            doc_row = await doc_result.fetchone()

            document = Document(
                id=doc_row[0],
                path=doc_row[1],
                sha256=doc_row[2],
                size_bytes=doc_row[3],
                modified_at=doc_row[4],
                created_at=doc_row[5],
            )

            return document, is_new

    async def create_ingestion_job(self, files_total: int) -> IngestionJob:
        """Create a new ingestion job."""
        async with db.transaction() as conn:
            result = await conn.execute(
                INSERT_INGESTION_JOB,
                {
                    "stage": IngestionStage.SCANNING.value,
                    "status": IngestionStatus.RUNNING.value,
                    "files_total": files_total,
                },
            )
            row = await result.fetchone()
            job_id = row[0]

            # Fetch job within same transaction
            job_result = await conn.execute(
                "SELECT id, stage, status, error_message, files_total, files_processed, files_deduped, chunks_created, started_at, completed_at FROM ingestion_jobs WHERE id = %s",
                (str(job_id),),
            )
            job_row = await job_result.fetchone()

            return IngestionJob(
                id=job_row[0],
                stage=IngestionStage(job_row[1]),
                status=IngestionStatus(job_row[2]),
                error_message=job_row[3],
                files_total=job_row[4],
                files_processed=job_row[5],
                files_deduped=job_row[6],
                chunks_created=job_row[7],
                started_at=job_row[8],
                completed_at=job_row[9],
            )

    async def update_ingestion_job(
        self,
        job_id: UUID,
        stage: IngestionStage | None = None,
        status: IngestionStatus | None = None,
        error_message: str | None = None,
        files_processed: int | None = None,
        files_deduped: int | None = None,
        chunks_created: int | None = None,
        completed_at: datetime | None = None,
    ) -> IngestionJob:
        """Update ingestion job fields."""
        # Get current values first
        current = await self.get_ingestion_job(job_id)

        async with db.transaction() as conn:
            await conn.execute(
                UPDATE_INGESTION_JOB,
                {
                    "job_id": job_id,
                    "stage": stage.value if stage else current.stage.value,
                    "status": status.value if status else current.status.value,
                    "error_message": error_message if error_message is not None else current.error_message,
                    "files_processed": files_processed if files_processed is not None else current.files_processed,
                    "files_deduped": files_deduped if files_deduped is not None else current.files_deduped,
                    "chunks_created": chunks_created if chunks_created is not None else current.chunks_created,
                    "completed_at": (
                        completed_at if completed_at is not None else current.completed_at
                    ),
                },
            )

        return await self.get_ingestion_job(job_id)

    async def get_ingestion_job(self, job_id: UUID) -> IngestionJob:
        """Get ingestion job by ID."""
        async with db.connection() as conn:
            result = await conn.execute(
                "SELECT id, stage, status, error_message, files_total, files_processed, files_deduped, chunks_created, started_at, completed_at FROM ingestion_jobs WHERE id = %s",
                (str(job_id),),
            )
            row = await result.fetchone()
            if not row:
                raise ValueError(f"Ingestion job {job_id} not found")

            return IngestionJob(
                id=row[0],
                stage=IngestionStage(row[1]),
                status=IngestionStatus(row[2]),
                error_message=row[3],
                files_total=row[4],
                files_processed=row[5],
                files_deduped=row[6],
                chunks_created=row[7],
                started_at=row[8],
                completed_at=row[9],
            )

    async def scan_files(self) -> AsyncGenerator[Path, None]:
        """Yield all files in corpus path recursively."""
        for file_path in self.corpus_path.rglob("*"):
            if file_path.is_file():
                yield file_path

    async def count_files(self) -> int:
        """Count total files in corpus."""
        count = 0
        async for _ in self.scan_files():
            count += 1
        return count

    async def count_chunks_for_document(self, document_id: UUID) -> int:
        """Return number of child chunks already stored for a document."""
        async with db.connection() as conn:
            result = await conn.execute(
                "SELECT count(*) FROM chunks "
                "WHERE parent_id IN (SELECT id FROM parents WHERE document_id = %s)",
                (str(document_id),),
            )
            row = await result.fetchone()
            return int(row[0])

    async def process_file(self, file_path: Path, job_id: UUID) -> ScanResult:
        """Process a single file: hash, dedupe, update job."""
        sha256 = await self.compute_sha256(file_path)
        size_bytes, modified_at = await self.get_file_info(file_path)

        # Get relative path from corpus root
        try:
            relative_path = str(file_path.relative_to(self.corpus_path))
        except ValueError:
            relative_path = str(file_path)

        scan_result = ScanResult(
            path=relative_path,
            sha256=sha256,
            size_bytes=size_bytes,
            modified_at=modified_at,
            is_new=False,
            document_id=UUID(int=0),
        )

        document, is_new = await self.upsert_document(scan_result)
        scan_result.is_new = is_new
        scan_result.document_id = document.id

        return scan_result

    async def run_ingestion(self) -> IngestionJob:
        """Run full ingestion scan on corpus path."""
        files_total = await self.count_files()
        job = await self.create_ingestion_job(files_total)

        try:
            # Update stage to hashing
            await self.update_ingestion_job(job.id, stage=IngestionStage.HASHING)

            processed = 0
            deduped = 0

            async for file_path in self.scan_files():
                result = await self.process_file(file_path, job.id)
                processed += 1
                if not result.is_new:
                    deduped += 1

                # Update progress
                await self.update_ingestion_job(
                    job.id,
                    files_processed=processed,
                    files_deduped=deduped,
                )

            # Mark completed
            await self.update_ingestion_job(
                job.id,
                stage=IngestionStage.COMPLETED,
                status=IngestionStatus.COMPLETED,
                completed_at=datetime.now(UTC),
            )

        except Exception as e:
            await self.update_ingestion_job(
                job.id,
                stage=IngestionStage.FAILED,
                status=IngestionStatus.FAILED,
                error_message=str(e),
                completed_at=datetime.now(UTC),
            )
            raise

        return await self.get_ingestion_job(job.id)
