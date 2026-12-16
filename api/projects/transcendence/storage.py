"""One private PostgreSQL database on the existing server, including older volumes."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone

from asyncpg import PostgresError
from sqlalchemy import delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.ft_transcendence.db import Base
from backend.ft_transcendence.models import Demo

log = logging.getLogger(__name__)


class Store:
    def __init__(self, url: str):
        self.url = make_url(url)
        self.engine = create_async_engine(self.url, pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.lock = asyncio.Lock()
        self.ready = False

    async def ensure(self):
        async with self.lock:
            if self.ready:
                return
            # The entrypoint SQL only runs on empty volumes.
            if self.url.database == "transcendence":
                admin = create_async_engine(
                    self.url.set(database="postgres"), isolation_level="AUTOCOMMIT"
                )
                try:
                    async with admin.connect() as conn:
                        if not await conn.scalar(
                            text(
                                "SELECT 1 FROM pg_database WHERE datname='transcendence'"
                            )
                        ):
                            await conn.execute(text("CREATE DATABASE transcendence"))
                finally:
                    await admin.dispose()
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            self.ready = True

    async def purge(self):
        await self.ensure()
        async with self.sessions.begin() as db:
            await db.execute(
                delete(Demo).where(Demo.expires_at <= datetime.now(timezone.utc))
            )

    async def sweep(self):
        while True:
            try:
                await self.purge()
            except (SQLAlchemyError, PostgresError, OSError):
                log.warning("Transcendence cleanup unavailable, retrying in one minute")
            await asyncio.sleep(60)


store = Store(
    os.getenv("TRANSCENDENCE_DATABASE_URL")
    or "postgresql+asyncpg://traceops:traceops@postgres:5432/transcendence"
)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(store.sweep())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await store.engine.dispose()
