"""Keeps the history of backup runs in a SQLite database."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from sqlalchemy import URL, DateTime, create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.types import TypeDecorator

DATABASE_NAME = "history.db"


class HistoryError(Exception):
    """The history database cannot be read or written."""


class RunStatus(StrEnum):
    SUCCESS = "success"
    INCOMPLETE = "incomplete"
    FAILED = "failed"


class UtcDateTime(TypeDecorator[datetime]):
    """SQLite does not store time zones, so keep every time in UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> Any:
        return value and value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: Any, dialect: Any) -> datetime | None:
        return value and value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    """Base class of all tables."""


class BackupRun(Base):
    """One attempt to make a backup. A failed run has no snapshot or counts."""

    __tablename__ = "backup_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(UtcDateTime)
    status: Mapped[RunStatus]
    snapshot_id: Mapped[str | None]
    files_new: Mapped[int | None]
    files_changed: Mapped[int | None]
    files_total: Mapped[int | None]
    bytes_added: Mapped[int | None]
    duration_seconds: Mapped[float | None]
    message: Mapped[str | None]


def save_run(data_dir: Path, run: BackupRun) -> None:
    """Add one run to the history."""
    with _open_session(data_dir) as session:
        session.add(run)
        session.commit()


def latest_runs(data_dir: Path, limit: int) -> list[BackupRun]:
    """Return the newest runs, the most recent first."""
    query = select(BackupRun).order_by(BackupRun.id.desc()).limit(limit)
    with _open_session(data_dir) as session:
        return list(session.scalars(query))


@contextmanager
def _open_session(data_dir: Path) -> Iterator[Session]:
    """Open the database, creating the file and tables on first use."""
    path = data_dir / DATABASE_NAME
    engine = create_engine(URL.create("sqlite", database=str(path)))
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            yield session
    except (OSError, SQLAlchemyError) as error:
        raise HistoryError(f"Cannot use {path}: {error}") from error
    finally:
        engine.dispose()
