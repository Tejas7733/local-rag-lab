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
from app.services.chunker import ChunkConfig
from app.services.document_parser import DocumentParseError, parse_document
from app.services.ingest_scanner import IngestScanner
from app.services.real_embedder import RealEmbedder
from app.services.storage import store_document


@dataclass
class ProcessedFile:
    """Outcome of processing a single corpus file."""

    path: str
    is_new: bool
    parents: int = 0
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
        """Process every corpus file for ``job_id``: parse→chunk→embed→store."""
        await self.scanner.update_ingestion_job(job_id, stage=IngestionStage.PARSING)

        processed = 0
        deduped = 0
        chunks_created = 0

        async for file_path in self.scanner.scan_files():
            scan_result = await self.scanner.process_file(file_path, job_id)

            if not scan_result.is_new:
                deduped += 1
                continue

            try:
                processed_file = await self.process_file(
                    file_path, scan_result.document_id, job_id
                )
            except DocumentParseError as exc:
                # corrupt → fail this file, continue with the rest
                processed += 1
                await self._record_error(job_id, str(exc))
                continue
            except ValueError as exc:
                # empty text → fail this file, continue with the rest
                processed += 1
                await self._record_error(job_id, str(exc))
                continue

            chunks_created += processed_file.parents
            processed += 1

            await self.scanner.update_ingestion_job(
                job_id,
                files_processed=processed,
                files_deduped=deduped,
                chunks_created=chunks_created,
            )

        await self.scanner.update_ingestion_job(
            job_id,
            stage=IngestionStage.COMPLETED,
            status=IngestionStatus.COMPLETED,
            files_processed=processed,
            files_deduped=deduped,
            chunks_created=chunks_created,
            completed_at=datetime.now(UTC),
        )

    async def process_file(
        self, file_path: Path, document_id: UUID, job_id: UUID
    ) -> ProcessedFile:
        """Parse (to_thread), chunk, embed, store one new document."""
        text = await asyncio.to_thread(parse_document, file_path)
        if not text or not text.strip():
            raise ValueError(f"Empty text: {file_path}")

        await self.scanner.update_ingestion_job(job_id, stage=IngestionStage.EMBEDDING)
        async with db.transaction() as conn:
            parents = await store_document(
                conn, document_id, text, self.config, self.embedder
            )
        return ProcessedFile(
            path=str(file_path),
            is_new=True,
            parents=parents,
        )

    # --------------------------------------------------------------- errors
    async def _record_error(self, job_id: UUID, message: str) -> None:
        await self.scanner.update_ingestion_job(job_id, error_message=message)
