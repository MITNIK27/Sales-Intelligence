from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SeedPack(Base):
    """A starter set of data that has been applied to this database, once. Recorded so it is never
    applied again: something an administrator deletes later stays deleted."""

    __tablename__ = "seed_packs"

    name: Mapped[str] = mapped_column(String(60), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    rows_added: Mapped[int] = mapped_column(Integer, default=0)
