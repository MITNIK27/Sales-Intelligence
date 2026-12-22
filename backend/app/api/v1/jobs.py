import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.modules.auth.deps import signed_in
from app.modules.auth.models import User
from app.modules.auth.visibility import credits_for
from app.modules.jobs.schemas import JobStatus
from app.modules.jobs.service import get_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobStatus)
async def get_job_status(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(signed_in),
) -> JobStatus:
    job = await get_job(session, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    out = JobStatus.model_validate(job)
    # A search's job result repeats its summary; credit numbers only for roles that see cost.
    return out.model_copy(update={"result": credits_for(user.role, out.result)})
