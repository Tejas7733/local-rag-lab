"""Ingestion worker loop: claim one job, then parse→chunk→embed→store per file.

The worker claims the oldest running ingestion job, processes each corpus file
through ``parse_document`` (run in a thread so the blocking extractor never
blocks the loop), chunks the text, embeds with :class:`RealEmbedder`, and
stores via :func:`store_document`.  A file with empty text or a corrupt file
fails that file only -- the loop continues with the next file.  When no
running job remains the loop exits.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.db.models import IngestionStage, IngestionStatus
from app.db.session import db
from app.services.chunker import ChunkConfig, chunk_document
from app.services.document_parser import DocumentParseError, parse_document
from app.services.embedder import EmbeddingResult
from app.services.ingest_scanner import IngestScanner
from app.services.real_embedder import RealEmbedder
from app.services.storage import store_document


@dataclass
class ProcessedFile:
    """Outcome of processing a single corpus file."""

    path: str
    is_new: bool
    chunks: int = 0
    error: str | None = None


class IngestWorker:
    """Processes one ingestion job at a time until the queue is empty."""

    def __init__(
        self,
        corpus_path: str,
        embedder: RealEmbedder | None = None,
        config: ChunkConfig | None = None,
        poll_interval: float = 0.5,
    ) -> None:
        self.corpus_path = Path(corpus_path).resolve()
        self.scanner = IngestScanner(str(self.corpus_path))
        self.embedder = embedder or RealEmbedder()
        self.config = config or ChunkConfig()
        self.poll_interval = poll_interval

    # ---------------------------------------------------------------- claim
    async def claim_job(self) -> UUID | None:
        """Claim the oldest running job (``FOR UPDATE SKIP LOCKED``).

        Returns the job id, or ``None`` when the queue is empty.
        """
        async with db.transaction() as conn:
            result = await conn.execute(
                "SELECT id FROM ingestion_jobs "
                "WHERE status = %s "
                "ORDER BY started_at ASC "
                "LIMIT 1 FOR UPDATE SKIP LOCKED",
                (IngestionStatus.RUNNING.value,),
            )
            row = await result.fetchone()
            if row is None:
                return None
            return UUID(str(row[0]))

    # --------------------------------------------------------------- run
    async def run_once(self) -> bool:
        """Claim and process a single job. Returns ``False`` when idle."""
        job_id = await self.claim_job()
        if job_id is None:
            return False
        await self.process_job(job_id)
        return True

    async def run_forever(self) -> None:
        """Claim jobs until the queue is empty, then exit."""
        while await self.run_once():
            await asyncio.sleep(self.poll_interval)

    # ---------------------------------------------------------- job pipeline
    async def process_job(self, job_id: UUID) -> None:
        """Process every corpus file for ``job_id``: parse→chunk→embed→store.

        Re-stores documents that have 0 chunks (e.g. a previously failed run),
        skips documents that already have chunks, fails empty/corrupt files
        without aborting the job, and aggregates errors into the job record.
        ``chunks_created`` counts child chunks, not parents.
        """
        await self.scanner.update_ingestion_job(job_id, stage=IngestionStage.PARSING)

        processed = 0
        deduped = 0
        chunks_created = 0
        stored = 0
        errors: list[str] = []

        async for file_path in self.scanner.scan_files():
            scan_result = await self.scanner.process_file(file_path, job_id)

            # Re-store when no chunks exist; skip only when chunks already stored.
            if await self.scanner.count_chunks_for_document(scan_result.document_id) > 0:
                deduped += 1
                continue

            try:
                processed_file = await self.process_file(
                    file_path, scan_result.document_id, job_id
                )
            except (DocumentParseError, ValueError) as exc:
                # fail this file only; continue with the rest
                processed += 1
                errors.append(f"{scan_result.path}: {exc}")
                continue

            chunks_created += processed_file.chunks
            stored += 1
            processed += 1

            await self.scanner.update_ingestion_job(
                job_id,
                files_processed=processed,
                files_deduped=deduped,
                chunks_created=chunks_created,
            )

        if errors:
            status = IngestionStatus.FAILED if stored == 0 else IngestionStatus.COMPLETED
            error_message = "; ".join(errors)
        else:
            status = IngestionStatus.COMPLETED
            error_message = None

        await self.scanner.update_ingestion_job(
            job_id,
            stage=IngestionStage.COMPLETED,
            status=status,
            files_processed=processed,
            files_deduped=deduped,
            chunks_created=chunks_created,
            error_message=error_message,
            completed_at=datetime.now(UTC),
        )

    async def process_file(
        self, file_path: Path, document_id: UUID, job_id: UUID
    ) -> ProcessedFile:
        """Parse (to_thread), chunk, embed_many (to_thread), store (no sync embed in txn)."""
        text = await asyncio.to_thread(parse_document, file_path)
        if not text or not text.strip():
            raise ValueError(f"Empty text: {file_path}")

        parents = chunk_document(text, self.config)
        child_contents = [c.content for parent in parents for c in parent.children]

        embeddings: dict[str, EmbeddingResult] = {}
        if child_contents:
            results = await asyncio.to_thread(self.embedder.embed_many, child_contents)
            embeddings = dict(zip(child_contents, results, strict=False))

        await self.scanner.update_ingestion_job(job_id, stage=IngestionStage.EMBEDDING)
        async with db.transaction() as conn:
            chunks = await store_document(
                conn, document_id, text, self.config, embeddings=embeddings
            )
        return ProcessedFile(
            path=str(file_path),
            is_new=True,
            chunks=chunks,
        )

    # --------------------------------------------------------------- errors
    async def _record_error(self, job_id: UUID, message: str) -> None:
        await self.scanner.update_ingestion_job(job_id, error_message=message)
