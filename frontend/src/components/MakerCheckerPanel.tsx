import { AlertTriangle, CheckCircle2, XCircle } from 'lucide-react';
import type { ComplianceCheckResult } from '../services/api';
import {
  buildMakerCheckerView,
  type MakerCheckerRuleView,
} from '../services/harness';
import { presentStatus, TONE_CLASSES } from '../services/presentation';
import { EvaluationKindBadge } from './EvaluationKindBadge';

interface MakerCheckerPanelProps {
  checks: ComplianceCheckResult[];
}

function percent(value: number | null): string {
  return value === null ? '—' : `${Math.round(value * 100)}%`;
}

function groundingLabel(value: boolean | null, positive: string, negative: string): string {
  if (value === null) return '—';
  return value ? positive : negative;
}

function MakerCheckerCard({ check, view }: { check: ComplianceCheckResult; view: MakerCheckerRuleView }) {
  const status = presentStatus(check.status);
  const DecisionIcon = check.status === 'COMPLIANT' ? CheckCircle2 : check.status === 'NON_COMPLIANT' ? XCircle : AlertTriangle;
  return (
    <li className="space-y-3 rounded-md border border-bndes-border bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 space-y-1">
          <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-bndes-ink">
            <span className="font-mono text-xs font-bold text-bndes-blue break-all">{view.ruleId}</span>
            <span className="break-words">{view.ruleTitle}</span>
          </p>
          <EvaluationKindBadge kind="HYBRID" />
        </div>
      </div>

      {view.unavailableReason ? (
        <p role="status" className="rounded border border-bndes-ochre-border bg-bndes-ochre-tint px-3 py-2 text-xs text-bndes-ochre-ink break-words">
          {view.unavailableReason}
        </p>
      ) : (
        <dl className="grid grid-cols-1 gap-x-6 gap-y-3 text-xs sm:grid-cols-2">
          <div className="min-w-0">
            <dt className="font-semibold text-bndes-ink-muted">Proposta do Maker</dt>
            <dd className="text-bndes-ink">{view.maker.assessmentLabel ?? '—'}</dd>
          </div>
          <div className="min-w-0">
            <dt className="font-semibold text-bndes-ink-muted">Citação literal</dt>
            <dd className="font-mono text-[11px] text-bndes-ink break-words">
              {view.maker.citation ?? 'Nenhuma citação proposta'}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="font-semibold text-bndes-ink-muted">Fundamentação</dt>
            <dd className="text-bndes-ink">
              {groundingLabel(view.grounded, 'Encontrada literalmente no documento', 'Não encontrada no documento')}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="font-semibold text-bndes-ink-muted">Pertinência</dt>
            <dd className="text-bndes-ink">
              {groundingLabel(view.related, 'Pertinente ao critério da regra', 'Não pertinente ao critério')}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="font-semibold text-bndes-ink-muted">Veredito do Checker</dt>
            <dd className="text-bndes-ink">
              {view.checker.verdictLabel}
              {view.checker.independentLabel && <> · avaliação independente: {view.checker.independentLabel}</>}
              {view.checker.hallucinationDetected === true && <> · alucinação sinalizada</>}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="font-semibold text-bndes-ink-muted">Confiança reportada pelo modelo</dt>
            <dd className="text-bndes-ink">
              Maker: {percent(view.maker.confidence)} · Checker: {percent(view.checker.confidence)}
            </dd>
          </div>
        </dl>
      )}

      <div className="space-y-2 border-t border-bndes-border pt-3">
        <p className="flex flex-wrap items-center gap-2 text-xs font-semibold text-bndes-ink-muted">
          <span>Decisão final do Harness:</span>
          <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-bold uppercase tracking-wider ${TONE_CLASSES[status.tone]}`}>
            <DecisionIcon className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{view.decision.label}</span>
          </span>
        </p>
        <ul className="list-disc space-y-0.5 pl-5 text-xs text-bndes-ink-secondary">
          {view.decision.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      </div>
    </li>
  );
}

/** Laudo: uma linha por regra hibrida (Maker propoe, Checker audita, Harness decide). */
export function MakerCheckerPanel({ checks }: MakerCheckerPanelProps) {
  const hybrid = checks.filter((check) => check.checker_type === 'MAKER_CHECKER');
  if (hybrid.length === 0) return null;

  return (
    <section aria-labelledby="maker-checker-title" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 id="maker-checker-title" className="text-sm font-bold text-bndes-blue">
          Avaliação Maker-Checker ({hybrid.length})
        </h4>
      </div>
      <ul className="space-y-3">
        {hybrid.map((check) => (
          <MakerCheckerCard key={check.rule_id} check={check} view={buildMakerCheckerView(check)} />
        ))}
      </ul>
    </section>
  );
}
