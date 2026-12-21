"""
Celery Task Queue Configuration.
"""

from celery import Celery
from celery.signals import (
    after_setup_logger,
    after_setup_task_logger,
    task_failure,
    task_postrun,
    task_prerun,
    task_retry,
    worker_process_init,
)
import logging
import os
import time
from app.core.config import settings

_celery_task_logger = logging.getLogger("app.celery.tasks")
_task_start_times: dict[str, float] = {}

celery_app = Celery(
    "ai_site_studio",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.tasks.ai_tasks",
        "app.tasks.preview_tasks",
        "app.tasks.email_tasks",
        "app.tasks.hosting_tasks",
        "app.tasks.domain_tasks",
        "app.tasks.retention_tasks",
        "app.tasks.deployment_tasks",
    ],
)


def _setup_celery_logging(logger=None, **_kwargs):
    from app.core.persistent_logging import configure_celery_logging
    configure_celery_logging(logger)


def _safe_args_summary(args, kwargs) -> str:
    raw = f"args={args!r} kwargs={kwargs!r}"
    return raw if len(raw) <= 240 else raw[:237] + "..."


@task_prerun.connect
def _log_task_prerun(task_id=None, task=None, args=None, kwargs=None, **_extra):
    key = str(task_id or "")
    if key:
        _task_start_times[key] = time.perf_counter()
    task_name = getattr(task, "name", str(task or "unknown"))
    retries = getattr(getattr(task, "request", None), "retries", 0)
    _celery_task_logger.info(
        "TASK STARTED  | id=%s | name=%s | retries=%s | %s",
        key or "-",
        task_name,
        retries,
        _safe_args_summary(args or (), kwargs or {}),
    )


@task_postrun.connect
def _log_task_postrun(task_id=None, task=None, state=None, **_extra):
    key = str(task_id or "")
    started = _task_start_times.pop(key, None)
    elapsed_ms = (time.perf_counter() - started) * 1000.0 if started is not None else 0.0
    task_name = getattr(task, "name", str(task or "unknown"))
    _celery_task_logger.info(
        "TASK FINISHED | id=%s | name=%s | state=%s | duration=%.1fms",
        key or "-",
        task_name,
        state or "UNKNOWN",
        elapsed_ms,
    )


@task_retry.connect
def _log_task_retry(request=None, reason=None, **_extra):
    task_id = getattr(request, "id", None) or "-"
    task_name = getattr(request, "task", None) or "unknown"
    _celery_task_logger.warning(
        "TASK RETRY    | id=%s | name=%s | reason=%s",
        task_id,
        task_name,
        reason,
    )


@task_failure.connect
def _log_task_failure(task_id=None, exception=None, sender=None, **_extra):
    key = str(task_id or "")
    started = _task_start_times.pop(key, None)
    elapsed_ms = (time.perf_counter() - started) * 1000.0 if started is not None else 0.0
    task_name = getattr(sender, "name", str(sender or "unknown"))
    _celery_task_logger.error(
        "TASK FAILED   | id=%s | name=%s | duration=%.1fms | error=%s",
        key or "-",
        task_name,
        elapsed_ms,
        exception,
    )


after_setup_logger.connect(_setup_celery_logging)
after_setup_task_logger.connect(_setup_celery_logging)
worker_process_init.connect(_setup_celery_logging)

# Optional configuration settings
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max runtime
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    broker_connection_retry_on_startup=True,
    worker_send_task_events=True,
    task_send_sent_event=True,
    worker_log_format="%(asctime)s | %(levelname)-7s | %(processName)s | %(message)s",
    worker_task_log_format="%(asctime)s | %(levelname)-7s | %(processName)s | [%(task_name)s(%(task_id)s)] %(message)s",
    beat_schedule={
        "recover-stuck-deployment-builds": {
            "task": "app.tasks.deployment_tasks.recover_stuck_deployments",
            "schedule": 60.0,
        },
        "purge-expired-preview-sessions": {
            "task": "app.tasks.retention_tasks.purge_expired_preview_sessions_task",
            "schedule": 3600.0,
        },
        "stop-expired-demo-backends": {
            "task": "app.tasks.retention_tasks.stop_expired_demo_backends_task",
            "schedule": 60.0,
        },
        "purge-expired-template-trash": {
            "task": "app.tasks.retention_tasks.purge_expired_trash_task",
            "schedule": 86400.0,
        },
        "purge-stale-telemetry-logs": {
            "task": "app.tasks.retention_tasks.purge_stale_telemetry_logs_task",
            "schedule": 86400.0,
        },
        "clear-settled-closed-account-payout-snapshots": {
            "task": "app.tasks.retention_tasks.clear_closed_account_withdrawal_details_task",
            "schedule": 86400.0,
        },
    },
)

# Compose explicitly sets an empty host when no isolated executor is provisioned.
# Native development leaves DOCKER_HOST unset and uses the local Docker SDK.
if os.environ.get("DOCKER_HOST") == "":
    celery_app.conf.beat_schedule.pop("stop-expired-demo-backends", None)

# Crucial for Upstash / Redis Cloud / AWS ElastiCache using rediss:// SSL scheme
if settings.REDIS_URL and settings.REDIS_URL.startswith("rediss://"):
    import ssl
    celery_app.conf.update(
        broker_use_ssl={"ssl_cert_reqs": ssl.CERT_REQUIRED},
        redis_backend_use_ssl={"ssl_cert_reqs": ssl.CERT_REQUIRED},
    )


@celery_app.task(bind=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
