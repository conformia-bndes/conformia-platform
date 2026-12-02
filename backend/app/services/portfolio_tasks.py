"""Tarefas agendadas. A janela de negocio e compartilhada com a API."""

from app.core.celery_app import celery
from app.core.config import settings
from app.db.session import SessionLocal
from app.services.delivery import dispatch_batch
from app.services.expiry_service import emit_expiry_alerts
from app.services.notifications import LogExpiryNotifier
from app.services.portfolio import business_date
from app.services.revalidation import revalidate_batch


@celery.task(name="portfolio.revalidate", ignore_result=True)
def revalidate() -> int:
    with SessionLocal.begin() as db:
        return revalidate_batch(db, business_date(), settings.PORTFOLIO_BATCH_SIZE)


@celery.task(name="portfolio.expiry", ignore_result=True)
def expiry() -> int:
    with SessionLocal.begin() as db:
        created, _ = emit_expiry_alerts(
            db,
            LogExpiryNotifier() if settings.EXPIRY_CHANNEL == "log" else None,
            today=business_date(),
            days=settings.EXPIRY_ALERT_DAYS,
            performed_by="CELERY_BEAT",
            active_only=True,
        )
        return created


@celery.task(name="portfolio.deliver", ignore_result=True)
def deliver() -> int:
    with SessionLocal() as db:
        return dispatch_batch(db, settings.PORTFOLIO_BATCH_SIZE)
