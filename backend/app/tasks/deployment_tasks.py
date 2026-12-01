"""Durable deployment build and recovery tasks."""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select, update

from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal, engine
from app.models.deployment import Deployment
from app.services.deployment_service import DeploymentService

logger = logging.getLogger(__name__)


@celery_app.task(
    name="app.tasks.deployment_tasks.run_deployment_pipeline",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def run_deployment_pipeline(deployment_id: str, version_str: str) -> None:
    """Claim a queued deployment once, then run the existing isolated pipeline."""
    async def run_and_dispose() -> None:
        deployment_uuid = uuid.UUID(str(deployment_id))
        now = datetime.now(timezone.utc)
        async with AsyncSessionLocal() as db:
            claim = await db.execute(
                update(Deployment)
                .where(
                    Deployment.id == deployment_uuid,
                    Deployment.status == "queued",
                    Deployment.current_version == version_str,
                )
                .values(status="building", updated_at=now)
            )
            if claim.rowcount != 1:
                await db.rollback()
                logger.info("Deployment task skipped because it is no longer queued: %s", deployment_uuid)
                return
            await db.commit()

        try:
            await DeploymentService.run_deployment_pipeline(deployment_uuid, version_str)
        except Exception:
            # Release the durable claim so Celery retry or the recovery sweep can
            # safely retry work that failed before the pipeline recorded a result.
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(Deployment)
                    .where(Deployment.id == deployment_uuid, Deployment.status == "building")
                    .values(status="queued", updated_at=datetime.now(timezone.utc))
                )
                await db.commit()
            raise
        finally:
            # Celery invokes this sync wrapper with a fresh asyncio loop per task.
            await engine.dispose()

    asyncio.run(run_and_dispose())


async def _recover_stuck_deployments() -> int:
    """Requeue work abandoned by a worker crash and redeliver old queued jobs."""
    now = datetime.now(timezone.utc)
    queued_cutoff = now - timedelta(minutes=2)
    building_cutoff = now - timedelta(minutes=90)
    async with AsyncSessionLocal() as db:
        rows_result = await db.execute(
            select(Deployment)
            .where(
                or_(
                    and_(Deployment.status == "queued", Deployment.updated_at < queued_cutoff),
                    and_(Deployment.status == "building", Deployment.updated_at < building_cutoff),
                )
            )
            .order_by(Deployment.updated_at.asc())
            .limit(100)
            .with_for_update(skip_locked=True)
        )
        rows = rows_result.scalars().all()
        jobs: list[tuple[str, str]] = []
        for deployment in rows:
            if deployment.status == "building":
                logger.warning("Requeuing stale deployment after worker timeout: %s", deployment.id)
                deployment.status = "queued"
            # Moving updated_at forward prevents overlapping beat instances from
            # enqueueing the same row repeatedly before a worker claims it.
            deployment.updated_at = now
            jobs.append((str(deployment.id), deployment.current_version or "v1.0"))
        await db.commit()

    for deployment_id, version_str in jobs:
        try:
            run_deployment_pipeline.apply_async(args=[deployment_id, version_str])
        except Exception:
            logger.exception("Could not enqueue recovered deployment %s", deployment_id)
    return len(jobs)


@celery_app.task(name="app.tasks.deployment_tasks.recover_stuck_deployments")
def recover_stuck_deployments() -> int:
    async def run_and_dispose() -> int:
        try:
            return await _recover_stuck_deployments()
        finally:
            await engine.dispose()

    return asyncio.run(run_and_dispose())
