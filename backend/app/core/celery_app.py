"""
Celery Task Queue Configuration.
"""

from celery import Celery
from celery.signals import after_setup_logger, after_setup_task_logger
import logging
import os
from app.core.config import settings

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


def _attach_pii_redaction(logger=None, **_kwargs):
    from app.core.logging_filter import PIIRedactionFilter
    target = logger or logging.getLogger()
    if not any(isinstance(existing, PIIRedactionFilter) for existing in target.filters):
        target.addFilter(PIIRedactionFilter())
    for handler in target.handlers:
        if not any(isinstance(existing, PIIRedactionFilter) for existing in handler.filters):
            handler.addFilter(PIIRedactionFilter())


after_setup_logger.connect(_attach_pii_redaction)
after_setup_task_logger.connect(_attach_pii_redaction)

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
