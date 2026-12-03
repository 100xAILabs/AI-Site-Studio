"""
Retention & Trash Cleanup Tasks.
Permanently removes soft-deleted templates and drafts that have exceeded the 30-day retention window.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.template import Template
from app.models.user import User
from app.models.withdrawal_request import WithdrawalRequest, WithdrawalStatus
from app.services.template_service import TemplateService
from app.core.celery_app import celery_app

logger = logging.getLogger(__name__)


async def purge_expired_trash_async() -> int:
    """
    Finds all soft-deleted templates where deleted_at is older than 30 days
    and permanently deletes them from storage, vectors, and database.
    """
    purged_count = 0
    failed_ids = []
    now = datetime.now(timezone.utc)
    thirty_days_ago = now - timedelta(days=30)

    async with AsyncSessionLocal() as db:
        try:
            stmt = (
                select(Template.id)
                .where(
                    Template.is_deleted.is_(True),
                    Template.deleted_at < thirty_days_ago,
                )
            )
            res = await db.execute(stmt)
            expired_ids = res.scalars().all()

            service = TemplateService(db)
            for t_id in expired_ids:
                try:
                    await service.permanent_delete_template(t_id, current_user=None)
                    purged_count += 1
                    logger.info(f"Permanently purged expired template/draft: {t_id}")
                except Exception as e:
                    logger.error(f"Failed to permanently purge template {t_id}: {e}")
                    failed_ids.append(str(t_id))

            if failed_ids:
                raise RuntimeError(f"Could not purge {len(failed_ids)} expired template records.")
            logger.info(f"Purge expired trash completed. Purged {purged_count} records.")
        except Exception as e:
            logger.error(f"Error during expired trash purge: {e}")
            raise

    return purged_count


@celery_app.task(
    name="app.tasks.retention_tasks.purge_expired_trash_task",
    autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3},
)
def purge_expired_trash_task() -> int:
    """Celery scheduled task wrapper for trash purge."""
    return asyncio.run(purge_expired_trash_async())


async def purge_expired_preview_sessions_async() -> int:
    """Purge preview sessions that have passed their expiration timestamp (F-30)."""
    purged = 0
    now = datetime.now(timezone.utc)
    from app.models.preview_session import PreviewSession
    from sqlalchemy import delete
    async with AsyncSessionLocal() as db:
        try:
            res = await db.execute(
                delete(PreviewSession).where(PreviewSession.expires_at.isnot(None), PreviewSession.expires_at < now)
            )
            purged = res.rowcount or 0
            await db.commit()
            logger.info(f"Purged {purged} expired preview sessions.")
        except Exception as e:
            await db.rollback()
            logger.error(f"Error purging expired preview sessions: {e}")
            raise
    return purged


async def stop_expired_demo_backends_async() -> int:
    """Stop stale demo containers and remove their isolated networks and volumes."""
    from app.services.studio_runtime import studio_runtime

    return await asyncio.to_thread(studio_runtime.stop_expired_demo_previews)


@celery_app.task(
    name="app.tasks.retention_tasks.stop_expired_demo_backends_task",
    autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3},
)
def stop_expired_demo_backends_task() -> int:
    return asyncio.run(stop_expired_demo_backends_async())


@celery_app.task(
    name="app.tasks.retention_tasks.purge_expired_preview_sessions_task",
    autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3},
)
def purge_expired_preview_sessions_task() -> int:
    return asyncio.run(purge_expired_preview_sessions_async())


async def purge_stale_telemetry_logs_async() -> int:
    """Apply documented operational retention windows while preserving active work."""
    now = datetime.now(timezone.utc)
    tamper_cutoff = now - timedelta(days=180)
    from app.models.tamper_alert import TamperAlert
    from app.models.analytics import AnalyticsEvent
    from app.models.ai_history import AIHistory
    from app.models.deployment import DeploymentLog
    from app.models.incident import SiteIncident
    from app.models.studio_build import StudioBuild, StudioBuildEvent, StudioBuildMessage
    from sqlalchemy import delete, update
    purged = 0
    async with AsyncSessionLocal() as db:
        try:
            purge_targets = (
                (TamperAlert, TamperAlert.created_at < tamper_cutoff),
                (AnalyticsEvent, AnalyticsEvent.created_at < tamper_cutoff),
                (AIHistory, AIHistory.created_at < tamper_cutoff),
                (DeploymentLog, DeploymentLog.timestamp < tamper_cutoff),
                (SiteIncident, (SiteIncident.created_at < now - timedelta(days=365)) & SiteIncident.status.in_(("resolved", "dismissed"))),
            )
            for model, predicate in purge_targets:
                result = await db.execute(delete(model).where(predicate))
                purged += result.rowcount or 0

            # Keep build records and generated projects available, but remove old
            # prompts, free-form answers, and chat/event content after one year.
            build_cutoff = now - timedelta(days=365)
            old_build_ids = list((await db.execute(
                select(StudioBuild.id).where(
                    StudioBuild.finished_at.isnot(None),
                    StudioBuild.finished_at < build_cutoff,
                )
            )).scalars().all())
            if old_build_ids:
                for model in (StudioBuildMessage, StudioBuildEvent):
                    result = await db.execute(delete(model).where(model.build_id.in_(old_build_ids)))
                    purged += result.rowcount or 0
                await db.execute(
                    update(StudioBuild)
                    .where(StudioBuild.id.in_(old_build_ids))
                    .values(
                        title="Archived build",
                        initial_prompt="",
                        answers={},
                        approved_prompt="",
                        result_summary="",
                        error_message="",
                        plan={},
                    )
                )
            await db.commit()
            logger.info("Applied stale telemetry and Studio build content retention; removed %d records.", purged)
        except Exception as e:
            await db.rollback()
            logger.error(f"Error purging stale tamper alerts: {e}")
            raise
    return purged


@celery_app.task(
    name="app.tasks.retention_tasks.purge_stale_telemetry_logs_task",
    autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3},
)
def purge_stale_telemetry_logs_task() -> int:
    return asyncio.run(purge_stale_telemetry_logs_async())


async def clear_closed_account_withdrawal_details_async() -> int:
    """Clear payout snapshots once a closed account's withdrawal is settled."""
    cleared = 0
    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(
                select(WithdrawalRequest)
                .join(User, WithdrawalRequest.seller_id == User.id)
                .where(
                    User.is_active.is_(False),
                    User.email.like("anonymized_%@privacy.local"),
                    WithdrawalRequest.status.in_([WithdrawalStatus.PAID, WithdrawalStatus.REJECTED]),
                )
                .limit(1000)
            )
            for withdrawal in result.scalars().all():
                withdrawal.bank_name = None
                withdrawal.account_number = None
                withdrawal.ifsc_code = None
                withdrawal.account_holder_name = None
                cleared += 1
            await db.commit()
            logger.info("Cleared payout details from %d settled closed-account withdrawal records.", cleared)
        except Exception as exc:
            await db.rollback()
            logger.error("Failed clearing settled closed-account withdrawal details (%s)", type(exc).__name__)
            raise
    return cleared


@celery_app.task(
    name="app.tasks.retention_tasks.clear_closed_account_withdrawal_details_task",
    autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3},
)
def clear_closed_account_withdrawal_details_task() -> int:
    return asyncio.run(clear_closed_account_withdrawal_details_async())

