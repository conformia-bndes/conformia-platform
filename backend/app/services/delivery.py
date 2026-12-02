"""Caixa de saida SMTP: reserva duravel, confirmacao de aceite e repeticao limitada."""

import hashlib
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.compliance import AuditLog
from app.db.models.portfolio import ExpiryDelivery, PortfolioDocument
from app.schemas.expiry import ExpiringDocumentItem
from app.services.portfolio import active_documents


def destination_key() -> str:
    return hashlib.sha256(settings.SMTP_TO.encode()).hexdigest()


def delivery_values(item: ExpiringDocumentItem, stage: str, actor: str, preview: bool) -> dict:
    destination = "log" if preview else destination_key()
    fields = (item.id, item.data_validade.isoformat(), stage, destination)
    return {
        "id": hashlib.sha256("\x1f".join(fields).encode()).hexdigest(),
        "document_id": item.id,
        "document_type": item.document_type,
        "validity": item.data_validade,
        "stage": stage,
        "destination": destination,
        "state": "LOGGED" if preview else "PENDING",
        "attempts": 0,
        "available_at": datetime.utcnow(),
        "performed_by": actor,
    }


def _send_smtp(message: EmailMessage) -> str:
    """Somente respostas inequívocas permitem uma nova tentativa sem duplicar a mensagem."""
    tls = ssl.create_default_context()
    smtp = None
    submitting = False
    try:
        if settings.SMTP_TLS == "ssl":
            smtp = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10, context=tls)
        else:
            smtp = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
            smtp.starttls(context=tls)
        if settings.SMTP_USERNAME:
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD.get_secret_value())
        submitting = True
        smtp.send_message(message)
        return "SENT"
    except smtplib.SMTPRecipientsRefused as exc:
        return "FAILED" if all(code >= 500 for code, _ in exc.recipients.values()) else "PENDING"
    except smtplib.SMTPResponseException as exc:
        return "FAILED" if exc.smtp_code >= 500 else "PENDING"
    except (OSError, smtplib.SMTPException):
        return "UNCERTAIN" if submitting else "PENDING"
    finally:
        if smtp is not None:
            smtp.close()


def _delivery_event(row: ExpiryDelivery, state: str, actor: str) -> AuditLog:
    return AuditLog(
        entity_type="DOCUMENT",
        entity_id=row.document_id,
        action="EXPIRY_ALERT_" + state,
        performed_by=actor,
        details={"delivery_id": row.id, "stage": row.stage, "attempt": row.attempts},
    )


def resolve_delivery(
    db: Session,
    delivery_id: str,
    expected: list[str],
    state: str,
    actor: str,
    extra: dict[str, Any] | None = None,
) -> bool:
    changed = db.execute(
        update(ExpiryDelivery)
        .where(ExpiryDelivery.id == delivery_id, ExpiryDelivery.state.in_(expected))
        .values(state=state, **(extra or {}))
    )
    if changed.rowcount != 1:
        return False
    db.add(_delivery_event(db.get(ExpiryDelivery, delivery_id), state, actor))
    return True


def dispatch_batch(db: Session, limit: int) -> int:
    """Executada pelo worker. Cada transacao confirma a reserva antes do envio."""
    if settings.EXPIRY_CHANNEL != "smtp":
        return 0
    now = datetime.utcnow()
    stale = (
        db.query(ExpiryDelivery.id)
        .filter(
            ExpiryDelivery.state == "SENDING",
            ExpiryDelivery.available_at < now - timedelta(minutes=20),
        )
        .limit(limit)
        .all()
    )
    for (delivery_id,) in stale:
        resolve_delivery(db, delivery_id, ["SENDING"], "UNCERTAIN", "SMTP_DISPATCHER")
    db.commit()
    ready = (
        db.query(ExpiryDelivery.id)
        .filter(ExpiryDelivery.state == "PENDING", ExpiryDelivery.available_at <= now)
        .order_by(ExpiryDelivery.available_at, ExpiryDelivery.id)
        .limit(limit)
        .all()
    )
    sent = 0
    for (delivery_id,) in ready:
        claim = db.execute(
            update(ExpiryDelivery)
            .where(
                ExpiryDelivery.id == delivery_id,
                ExpiryDelivery.state == "PENDING",
                ExpiryDelivery.available_at <= now,
            )
            .values(state="SENDING", attempts=ExpiryDelivery.attempts + 1, available_at=now)
        )
        if claim.rowcount != 1:
            db.rollback()
            continue
        row = db.get(ExpiryDelivery, delivery_id)
        active = db.query(
            active_documents()
            .where(
                # A consulta restringe as operacoes ativas ao documento deste aviso.
                PortfolioDocument.document_id
                == row.document_id
            )
            .exists()
        ).scalar()
        if row.destination != destination_key() or not active:
            resolve_delivery(db, delivery_id, ["SENDING"], "CANCELLED", "SMTP_DISPATCHER")
            db.commit()
            continue
        message = EmailMessage()
        message["To"], message["From"] = settings.SMTP_TO, settings.SMTP_FROM
        message["Message-ID"] = f"<{row.id}@{settings.SMTP_FROM.rsplit('@', 1)[1]}>"
        message["Subject"] = "Conform.IA - Alerta de validade de certidao"
        message.set_content(
            f"Documento: {row.document_id}\nValidade: {row.validity}\n"
            f"Estagio: {row.stage}\nConsulte a carteira autenticada."
        )
        attempts = row.attempts
        db.commit()
        state = _send_smtp(message)
        if state == "PENDING" and attempts >= 5:
            state = "FAILED"
        retry_at = datetime.utcnow() + timedelta(minutes=2 ** min(attempts, 5))
        changed = resolve_delivery(
            db, delivery_id, ["SENDING"], state, "SMTP_DISPATCHER", {"available_at": retry_at}
        )
        db.commit()
        sent += int(changed and state == "SENT")
    return sent


if __name__ == "__main__":
    # Operacao manual, util quando o agendador RF15 ainda nao esta instalado.
    from app.db.session import SessionLocal

    if settings.EXPIRY_CHANNEL != "smtp":
        raise SystemExit("O despacho exige EXPIRY_CHANNEL=smtp.")
    with SessionLocal() as session:
        print(f"Entregas aceitas pelo servidor SMTP: {dispatch_batch(session, 20)}")
