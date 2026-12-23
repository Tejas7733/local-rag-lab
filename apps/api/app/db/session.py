"""Database connection pool and session management."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from app.core.config import settings
from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool


class Database:
    """Manages the async PostgreSQL connection pool."""

    def __init__(self, dsn: str) -> None:
        self._pool: AsyncConnectionPool | None = None
        self._dsn = dsn

    async def connect(self) -> None:
        """Initialize the connection pool."""
        if self._pool is None:
            self._pool = AsyncConnectionPool(
                self._dsn,
                min_size=1,
                max_size=10,
                open=False,  # Don't open immediately, let context manager handle it
            )
            await self._pool.open()
            # Ensure pgvector extension is available
            async with self._pool.connection() as conn:
                await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")

    async def disconnect(self) -> None:
        """Close the connection pool."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @asynccontextmanager
    async def connection(self) -> AsyncGenerator[AsyncConnection, None]:
        """Get a connection from the pool."""
        if self._pool is None:
            await self.connect()
        async with self._pool.connection() as conn:
            yield conn

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[AsyncConnection, None]:
        """Get a connection with an active transaction."""
        if self._pool is None:
            await self.connect()
        async with self._pool.connection() as conn, conn.transaction():
            yield conn


db = Database(settings.database_url)
