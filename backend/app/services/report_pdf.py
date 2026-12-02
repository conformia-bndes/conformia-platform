"""Retrato do laudo vigente. A exportação lê registros sem executar uma nova avaliação."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.fonts import TTFFont
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.db.models.compliance import AuditLog, ComplianceCheck
from app.db.models.document import Document
from app.schemas.review import ReviewStateResponse
from app.services.review_service import get_review_state
from app.services.rules_engine import summarize_statuses


class ReportCheck(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    rule_id: str
    rule_title: str
    category: str
    status: str
    checker_type: str
    confidence_score: float | None = None
    findings: str | None = None
    evidence: Any = None


class ReportSnapshot(BaseModel):
    document_id: str
    document_filename: str
    document_type: str | None
    uploaded_at: datetime
    evaluated_at: datetime
    source_hash: str | None
    overall_status: str
    compliance_score: float
    checks: list[ReportCheck]
    review: ReviewStateResponse


def read_report_snapshot(db: Session, document_id: str) -> ReportSnapshot | None:
    # A reavaliação e o worker bloqueiam a mesma linha antes de substituir o laudo.
    doc = db.query(Document).filter_by(id=document_id).with_for_update(read=True).first()
    if not doc:
        return None
    checks = (
        db.query(ComplianceCheck)
        .filter_by(document_id=document_id)
        .order_by(ComplianceCheck.rule_id, ComplianceCheck.id)
        .all()
    )
    if not checks:
        return None
    audit = db.query(AuditLog).filter_by(entity_type="DOCUMENT", entity_id=document_id)
    upload = (
        audit.filter_by(action="DOCUMENT_UPLOADED")
        .order_by(AuditLog.created_at, AuditLog.id)
        .first()
    )
    evaluation = (
        audit.filter_by(action="COMPLIANCE_EVALUATION")
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .first()
    )
    upload_info = upload.details if upload and isinstance(upload.details, dict) else {}
    eval_info = evaluation.details if evaluation and isinstance(evaluation.details, dict) else {}
    meta = doc.extracted_metadata if isinstance(doc.extracted_metadata, dict) else {}
    extraction = meta.get("extraction")
    doc_type = extraction.get("document_type") if isinstance(extraction, dict) else None
    overall, score = summarize_statuses([check.status for check in checks])
    return ReportSnapshot(
        document_id=doc.id,
        document_filename=doc.original_filename,
        document_type=eval_info.get("document_type", doc_type),
        uploaded_at=doc.created_at,
        evaluated_at=max(check.created_at for check in checks),
        source_hash=upload_info.get("sha256"),
        overall_status=overall,
        compliance_score=score,
        checks=[ReportCheck.model_validate(check) for check in checks],
        review=ReviewStateResponse.model_validate(get_review_state(db, document_id)),
    )


def _utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


class ReportPdf(FPDF):
    def header(self) -> None:
        self.set_text_color(8, 60, 90)
        self.set_font("Helvetica", "B", 11)
        self.cell(0, 8, "Conform.IA  |  Conformidade documental", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(33, 114, 116)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(6)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "", 9)
        self.set_text_color(55, 70, 80)
        self.cell(0, 6, f"Conform.IA  |  Laudo técnico  |  Página {self.page_no()}", align="R")

    def paragraph(self, value: str, size: int = 10) -> None:
        self.set_font("Liberation", size=size)
        self.set_text_color(29, 48, 58)
        font = self.current_font
        assert isinstance(font, TTFFont)
        # Torna legíveis inclusive caracteres de fontes legadas fora da cobertura tipográfica.
        value = "".join(
            ch if ch == "\n" or ord(ch) in font.cmap else f"[U+{ord(ch):04X}]"
            for ch in value.replace("\r\n", "\n").replace("\t", "    ")
        )
        self.multi_cell(0, size * 0.51, value, align="L", new_x="LMARGIN", new_y="NEXT")

    def section(self, title: str) -> None:
        if self.will_page_break(24):
            self.add_page()
        self.ln(3)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(8, 60, 90)
        self.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")


def render_report(snapshot: ReportSnapshot) -> bytes:
    pdf = ReportPdf()
    pdf.set_margins(20, 15, 20)
    pdf.set_auto_page_break(True, margin=22)
    pdf.set_title("Laudo técnico de conformidade documental")
    pdf.set_creation_date(_utc(snapshot.evaluated_at))
    pdf.add_font(
        "Liberation",
        fname=Path(__file__).resolve().parents[1] / "assets" / "LiberationSans-Regular.ttf",
    )
    # A data interna do subset da fonte também deve independer do relógio do host.
    pdf.fonts["liberation"].ttfont.recalcTimestamp = False
    pdf.add_page()
    pdf.section("Laudo técnico de conformidade")
    pdf.paragraph(snapshot.document_filename, 14)
    pdf.paragraph(f"Documento: {snapshot.document_id}")
    pdf.paragraph(f"Tipologia: {snapshot.document_type or 'Não registrada'}")
    pdf.paragraph(
        f"Ingestão: {_utc(snapshot.uploaded_at).isoformat()}  |  "
        f"Verificação: {_utc(snapshot.evaluated_at).isoformat()}"
    )
    pdf.paragraph(f"SHA-256 do original: {snapshot.source_hash or 'Não registrado'}")
    pdf.section("Resultado e revisão humana")
    pdf.paragraph(
        f"Resultado automatizado: {snapshot.overall_status}  |  "
        f"Pontuação: {snapshot.compliance_score:g}"
    )
    pdf.paragraph(f"Estado da revisão: {snapshot.review.state}")
    if snapshot.review.final_decision:
        pdf.paragraph(f"Última decisão confirmada: {snapshot.review.final_decision}")
    pdf.paragraph(
        "Este documento registra o laudo vigente. "
        "O modelo técnico está pendente de homologação institucional."
    )
    pdf.section("Verificações e evidências")
    for check in snapshot.checks:
        if pdf.will_page_break(19):
            pdf.add_page()
        pdf.ln(2)
        pdf.paragraph(f"{check.rule_id}  |  {check.rule_title}", 12)
        pdf.paragraph(f"{check.category}  |  {check.checker_type}  |  {check.status}")
        if check.confidence_score is not None:
            pdf.paragraph(f"Confiança registrada: {check.confidence_score:g}")
        pdf.paragraph(check.findings or "Sem observações registradas.")
        evidence = check.evidence.copy() if isinstance(check.evidence, dict) else check.evidence
        citations = evidence.pop("citations", None) if isinstance(evidence, dict) else None
        if isinstance(citations, list):
            for item in citations:
                if isinstance(item, dict) and item.get("text"):
                    pdf.paragraph(f"Página {item.get('page') or 'não registrada'}: {item['text']}")
        if evidence:
            pdf.paragraph(
                "Evidência registrada: " + json.dumps(evidence, ensure_ascii=False, sort_keys=True)
            )
    pdf.section("Histórico Maker-Checker")
    if not snapshot.review.events:
        pdf.paragraph("Sem eventos de revisão humana registrados.")
    for event in snapshot.review.events:
        pdf.paragraph(
            f"{_utc(event.created_at).isoformat()}  |  {event.event_type}  |  "
            f"{event.actor_id} ({event.actor_role})"
        )
        pdf.paragraph(
            f"Evento {event.id}"
            + (f"  |  Proposta {event.resolves_id}" if event.resolves_id else "")
        )
        if event.decision:
            pdf.paragraph(f"Decisão proposta: {event.decision}")
        pdf.paragraph(event.justification)
    return bytes(pdf.output())
