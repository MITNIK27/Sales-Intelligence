"""`python -m app.modules.seed`: loads any starter data this database has not had yet. The worker
does the same when it starts, so this is only for doing it by hand."""

import asyncio
import sys

from app.core.logging import configure_logging
from app.db import models as _models  # noqa: F401 - registers all models with SQLAlchemy
from app.db.session import SessionLocal
from app.modules.seed.loader import apply_seed_packs


async def _run() -> int:
    async with SessionLocal() as session:
        applied = await apply_seed_packs(session)
    print(f"starter data applied: {applied or 'nothing new'}")
    return 0


if __name__ == "__main__":
    configure_logging()
    sys.exit(asyncio.run(_run()))
