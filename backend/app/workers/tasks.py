"""Background tasks (Celery). Each task uses its own database session."""
from __future__ import annotations

from datetime import timedelta

from app.core.logging import get_logger
from app.database.session import SessionLocal
from app.models import BackgroundJob, UserSession
from app.models.user import utcnow
from app.providers.registry import get_registry
from app.services.alerts_service import evaluate_alerts
from app.services.ingest import ingest_listing
from app.workers.celery_app import celery_app

logger = get_logger("pickwise.workers")


@celery_app.task(name="pickwise.check_price_alerts")
def check_price_alerts() -> dict:
    db = SessionLocal()
    try:
        result = evaluate_alerts(db)
        logger.info("Price alert check: %s checked, %s triggered", result["checked"], len(result["triggered"]))
        return {"checked": result["checked"], "triggered": len(result["triggered"])}
    finally:
        db.close()


@celery_app.task(name="pickwise.refresh_catalog")
def refresh_catalog() -> dict:
    db = SessionLocal()
    job = BackgroundJob(job_type="refresh_catalog", status="running", started_at=utcnow(), progress={}, result={})
    db.add(job)
    db.commit()
    refreshed = 0
    try:
        registry = get_registry()
        for provider in registry.active_for_mode():
            if provider.is_synthetic:
                continue
            try:
                listings = provider.search_products("", None, 50)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Provider refresh failed: %s: %s", provider.name, exc)
                continue
            for listing in listings:
                try:
                    ingest_listing(db, listing)
                    refreshed += 1
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Ingest failed: %s", exc)
        job.status = "done"
        job.result = {"refreshed": refreshed}
    except Exception as exc:  # noqa: BLE001
        job.status = "failed"
        job.error = str(exc)[:500]
    finally:
        job.finished_at = utcnow()
        db.commit()
        db.close()
    return {"refreshed": refreshed}


@celery_app.task(name="pickwise.cleanup_sessions")
def cleanup_sessions() -> dict:
    db = SessionLocal()
    try:
        cutoff = utcnow() - timedelta(days=30)
        deleted = db.query(UserSession).filter(UserSession.expires_at < cutoff).delete()
        db.commit()
        return {"deleted_sessions": deleted}
    finally:
        db.close()
