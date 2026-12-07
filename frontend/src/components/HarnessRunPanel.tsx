import { useEffect, useState, type ReactNode } from 'react';
import { CheckCircle2, MinusCircle, RefreshCw, XCircle, X } from 'lucide-react';
import { HARNESS_POLL_TIMEOUT_MS, useHarnessRun } from '../hooks/useHarnessRun';
import {
  deriveHarnessProgress,
  formatDuration,
  HARNESS_RUN_STATUS_PRESENTATION,
  HARNESS_TRIGGER_LABELS,
  type HarnessEventStatus,
  type HarnessRun,
  type HarnessTimelineItem,
  isRunActive,
  parseServerTimestamp,
  runElapsedMs,
  toTimelineItems,
} from '../services/harness';
import { TONE_CLASSES } from '../services/presentation';
import { EvaluationKindBadge } from './EvaluationKindBadge';
import { ErrorState } from './ui/ErrorState';
import { LoadingState } from './ui/LoadingState';
import { Button } from './ui/Button';

interface HarnessRunPanelProps {
  documentId: string;
  documentName: string | null;
  onClose?: () => void;
}

const EVENT_STATUS_TONE: Record<HarnessEventStatus, string> = {
  STARTED: 'bg-bndes-blue-tint text-bndes-blue border-bndes-blue-border',
  SUCCEEDED: 'bg-bndes-green-tint text-bndes-green-ink border-bndes-green-border',
  FAILED: 'bg-bndes-orange-tint text-bndes-orange-ink border-bndes-orange-border',
  SKIPPED: 'bg-bndes-surface-muted text-bndes-ink-secondary border-bndes-border',
  RETRYING: 'bg-bndes-ochre-tint text-bndes-ochre-ink border-bndes-ochre-border',
};

function EventStatusIcon({ status }: { status: HarnessEventStatus }): ReactNode {
  const className = 'h-3.5 w-3.5 shrink-0';
  switch (status) {
    case 'STARTED':
      return <RefreshCw className={`${className} animate-spin motion-reduce:animate-none`} aria-hidden="true" />;
    case 'SUCCEEDED':
      return <CheckCircle2 className={className} aria-hidden="true" />;
    case 'FAILED':
      return <XCircle className={className} aria-hidden="true" />;
    case 'SKIPPED':
      return <MinusCircle className={className} aria-hidden="true" />;
    case 'RETRYING':
      return <RefreshCw className={className} aria-hidden="true" />;
  }
}

function shortId(value: string | null): string {
  return value ? value.slice(0, 8) : '—';
}

function formatTimestamp(value: string | null): string {
  const ms = parseServerTimestamp(value);
  return ms === null ? '—' : new Date(ms).toLocaleString('pt-BR');
}

function TimelineRow({ item }: { item: HarnessTimelineItem }) {
  return (
    <li
      data-stage={item.stage}
      data-status={item.status}
      tabIndex={0}
      className="rounded-md border border-bndes-border bg-white p-3 space-y-2 transition-colors duration-150 motion-reduce:transition-none hover:bg-bndes-bg/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 space-y-0.5">
          <p className="text-sm font-semibold text-bndes-ink break-words">
            <span className="mr-1.5 font-mono text-[11px] text-bndes-ink-muted">#{item.sequence}</span>
            {item.stageLabel}
            {item.ruleId && (
              <span className="ml-2 font-mono text-[11px] font-normal text-bndes-ink-secondary break-all">{item.ruleId}</span>
            )}
          </p>
          <p className="text-xs text-bndes-ink-secondary">
            Duração: <span className="font-mono">{item.durationLabel}</span>
            {item.blockLabel && <> • {item.blockLabel}</>}
            {item.attempt > 1 && <> • Tentativa Celery {item.attempt}</>}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <EvaluationKindBadge kind={item.kind} />
          <span
            className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-semibold ${EVENT_STATUS_TONE[item.status]}`}
          >
            <EventStatusIcon status={item.status} />
            <span>{item.statusLabel}</span>
          </span>
        </div>
      </div>
      {item.message && (
        <p className={`text-xs ${item.isFailure ? 'text-bndes-orange-ink' : 'text-bndes-ink-secondary'}`}>
          {item.message}
        </p>
      )}
      {item.metrics.length > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label={`Contadores de ${item.stageLabel}`}>
          {item.metrics.map((metric) => (
            <li
              key={metric.key}
              className="rounded bg-bndes-surface-muted px-2 py-0.5 text-[11px] text-bndes-ink-secondary border border-bndes-border break-words"
            >
              {metric.label}: <span className="font-semibold text-bndes-ink">{metric.value}</span>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function RunHeader({ run, elapsedMs }: { run: HarnessRun; elapsedMs: number | null }) {
  const status = HARNESS_RUN_STATUS_PRESENTATION[run.status];
  const modelLabel = run.provider && run.model
    ? `${run.provider} · ${run.model}`
    : run.provider ?? 'Sem avaliação por IA nesta execução';
  const fields: Array<{ label: string; value: string }> = [
    { label: 'Execução', value: shortId(run.id) },
    { label: 'Gatilho', value: HARNESS_TRIGGER_LABELS[run.trigger] },
    { label: 'Tarefa', value: shortId(run.task_id) },
    { label: 'Tentativa', value: String(run.attempt) },
    { label: 'Provedor e modelo', value: modelLabel },
    { label: 'Início', value: formatTimestamp(run.started_at) },
    { label: 'Tempo total', value: formatDuration(elapsedMs) },
  ];
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-xs sm:grid-cols-2 lg:grid-cols-4 min-w-0 flex-1">
        {fields.map((field) => (
          <div key={field.label} className="min-w-0">
            <dt className="font-semibold text-bndes-ink-muted">{field.label}</dt>
            <dd className="font-mono text-bndes-ink break-all">{field.value}</dd>
          </div>
        ))}
      </dl>
      <span
        aria-live="polite"
        className={`shrink-0 rounded px-3 py-1 text-xs font-bold uppercase tracking-wider ${TONE_CLASSES[status.tone]}`}
      >
        {status.label}
      </span>
    </div>
  );
}

function ProgressBar({ done, total, label }: { done: number; total: number; label: string }) {
  const percent = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
  return (
    <div className="space-y-1">
      <p className="text-xs text-bndes-ink-secondary">
        {label}: <span className="font-semibold text-bndes-ink">{done} de {total}</span>
      </p>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        className="h-1.5 w-full overflow-hidden rounded bg-bndes-surface-muted"
      >
        <div
          className="h-full rounded bg-bndes-blue transition-[width] duration-200 motion-reduce:transition-none"
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  );
}

export function HarnessRunPanel({ documentId, documentName, onClose }: HarnessRunPanelProps) {
  const { snapshot, connection, errorMessage, totalRules, retry } = useHarnessRun(documentId);
  const run = snapshot?.run ?? null;
  const running = isRunActive(run);
  const [now, setNow] = useState<number>(() => Date.now());

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [running]);

  const heading = (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <h3 id="harness-run-title" className="text-sm font-bold text-bndes-blue">
          Execução do pipeline
        </h3>
        {documentName && <p className="text-xs text-bndes-ink-secondary break-words">{documentName}</p>}
      </div>
      {onClose && (
        <Button onClick={onClose} aria-label="Fechar acompanhamento da execução" className="min-h-11 sm:min-h-8 px-2">
          <X className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Fechar</span>
        </Button>
      )}
    </div>
  );

  let body: ReactNode;
  if (snapshot === null && connection === 'loading') {
    body = <LoadingState label="Consultando a última execução do documento..." rows={2} />;
  } else if (connection === 'error') {
    body = <ErrorState message={errorMessage ?? 'Não foi possível acompanhar a execução.'} onRetry={retry} />;
  } else if (run === null) {
    body = <p className="text-sm text-bndes-ink-muted">Nenhuma execução registrada para este documento.</p>;
  } else {
    const items = toTimelineItems(snapshot?.events ?? []);
    const progress = deriveHarnessProgress(snapshot?.events ?? [], totalRules);
    const hasCounter = progress.blocks !== null || progress.rules !== null;
    body = (
      <div className="space-y-5">
        <RunHeader run={run} elapsedMs={runElapsedMs(run, now)} />

        {connection === 'retrying' && (
          <p role="status" aria-live="polite" className="rounded border border-bndes-ochre-border bg-bndes-ochre-tint px-3 py-2 text-xs text-bndes-ochre-ink">
            Conexão interrompida, tentando novamente…
          </p>
        )}
        {connection === 'timeout' && (
          <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded border border-bndes-orange-border bg-bndes-orange-tint px-3 py-2 text-xs text-bndes-orange-ink">
            <span className="min-w-0">
              O acompanhamento foi interrompido após {HARNESS_POLL_TIMEOUT_MS / 60_000} minutos sem conclusão. A execução pode continuar no servidor.
            </span>
            <Button onClick={retry}>Acompanhar novamente</Button>
          </div>
        )}

        {running && (
          <div className="space-y-3" aria-label="Progresso da execução">
            {progress.blocks && (
              <ProgressBar done={progress.blocks.done} total={progress.blocks.total} label="Blocos avaliados" />
            )}
            {progress.rules && (
              <ProgressBar done={progress.rules.done} total={progress.rules.total} label="Regras concluídas" />
            )}
            {!hasCounter && (
              <div className="space-y-1">
                <p className="text-xs text-bndes-ink-secondary">Aguardando contadores da execução…</p>
                <div role="progressbar" aria-label="Progresso indeterminado" className="h-1.5 w-full overflow-hidden rounded bg-bndes-surface-muted">
                  <div className="h-full w-1/3 rounded bg-bndes-blue-2 animate-pulse motion-reduce:animate-none" />
                </div>
              </div>
            )}
          </div>
        )}
        <p className="text-xs text-bndes-ink-secondary">
          Etapas concluídas: <span className="font-semibold text-bndes-ink">{progress.stagesCompleted}</span>
          {' '}• Eventos registrados: <span className="font-semibold text-bndes-ink">{items.length}</span>
        </p>
        <p className="text-[11px] text-bndes-ink-muted">Gatilho: {HARNESS_TRIGGER_LABELS[run.trigger]}.</p>

        {items.length === 0 ? (
          <p className="text-sm text-bndes-ink-muted">Aguardando o primeiro evento da execução.</p>
        ) : (
          <ol aria-label="Linha do tempo da execução" className="space-y-2">
            {items.map((item) => (
              <TimelineRow key={item.sequence} item={item} />
            ))}
          </ol>
        )}

        {connection === 'stopped' && (
          <p className="text-xs text-bndes-ink-secondary" role="status">
            {run.status === 'COMPLETED'
              ? 'Execução concluída.'
              : `Execução encerrada: ${HARNESS_RUN_STATUS_PRESENTATION[run.status].label}.`}
          </p>
        )}
      </div>
    );
  }

  return (
    <section aria-labelledby="harness-run-title" className="space-y-4 rounded-md border border-bndes-border border-t-[3px] border-t-bndes-blue bg-white p-5 shadow-(--shadow-bndes-card) min-w-0">
      {heading}
      {body}
    </section>
  );
}
