import { apiClient, resourceId, type ComplianceCheckResult } from './api';
import { presentStatus, type StatusPresentation } from './presentation';

// Contrato de leitura do harness (docs/development/harness.md, secao 5).
// Toda informacao exibida vem da API: nenhum evento, porcentagem ou metrica e simulado aqui.

export const HARNESS_STAGES = [
  'INGEST',
  'STORE',
  'QUEUE',
  'EXTRACT',
  'OCR',
  'CLASSIFY',
  'RULES_DETERMINISTIC',
  'MAKER',
  'CHECKER',
  'VALIDATE',
  'PERSIST',
] as const;
export type HarnessStage = (typeof HARNESS_STAGES)[number];

export const HARNESS_EVENT_STATUSES = ['STARTED', 'SUCCEEDED', 'FAILED', 'SKIPPED', 'RETRYING'] as const;
export type HarnessEventStatus = (typeof HARNESS_EVENT_STATUSES)[number];

export const HARNESS_RUN_STATUSES = ['RUNNING', 'COMPLETED', 'FAILED', 'EXTRACTION_FAILED'] as const;
export type HarnessRunStatus = (typeof HARNESS_RUN_STATUSES)[number];

export const HARNESS_TRIGGERS = ['UPLOAD', 'VERIFY'] as const;
export type HarnessTrigger = (typeof HARNESS_TRIGGERS)[number];

export type HarnessMetricValue = boolean | number | string;

export interface HarnessRun {
  id: string;
  document_id: string;
  trigger: HarnessTrigger;
  task_id: string | null;
  attempt: number;
  status: HarnessRunStatus;
  started_at: string;
  finished_at: string | null;
  provider: string | null;
  model: string | null;
}

export interface HarnessEvent {
  sequence: number;
  stage: HarnessStage;
  status: HarnessEventStatus;
  rule_id: string | null;
  chunk_index: number | null;
  chunk_total: number | null;
  attempt: number;
  started_at: string | null;
  ended_at: string | null;
  duration_ms: number | null;
  message_code: string | null;
  metrics: Record<string, HarnessMetricValue> | null;
}

export interface LatestHarnessRunResponse {
  run: HarnessRun | null;
  events: HarnessEvent[];
  next_after_seq: number;
}

/** Erro de contrato: a resposta da API nao tem o formato documentado. */
export class HarnessContractError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'HarnessContractError';
  }
}

const CODE_PATTERN = /^[A-Z][A-Z0-9_]{0,59}$/;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function expectString(value: unknown, field: string): string {
  if (typeof value !== 'string') throw new HarnessContractError(`Campo ${field} fora do contrato.`);
  return value;
}

function optionalString(value: unknown, field: string): string | null {
  if (value === null || value === undefined) return null;
  return expectString(value, field);
}

function expectInt(value: unknown, field: string): number {
  if (typeof value !== 'number' || !Number.isInteger(value)) {
    throw new HarnessContractError(`Campo ${field} fora do contrato.`);
  }
  return value;
}

function optionalInt(value: unknown, field: string): number | null {
  if (value === null || value === undefined) return null;
  return expectInt(value, field);
}

function oneOf<T extends string>(value: unknown, allowed: readonly T[], field: string): T {
  if (typeof value !== 'string' || !(allowed as readonly string[]).includes(value)) {
    throw new HarnessContractError(`Campo ${field} fora do contrato.`);
  }
  return value as T;
}

function parseMetrics(value: unknown): Record<string, HarnessMetricValue> | null {
  if (value === null || value === undefined) return null;
  if (!isRecord(value)) throw new HarnessContractError('Campo metrics fora do contrato.');
  const metrics: Record<string, HarnessMetricValue> = {};
  for (const [key, item] of Object.entries(value)) {
    if (typeof item !== 'boolean' && typeof item !== 'number' && typeof item !== 'string') {
      throw new HarnessContractError('Metrica com tipo nao permitido.');
    }
    metrics[key] = item;
  }
  return metrics;
}

function parseRun(value: unknown): HarnessRun {
  if (!isRecord(value)) throw new HarnessContractError('Campo run fora do contrato.');
  return {
    id: expectString(value.id, 'run.id'),
    document_id: expectString(value.document_id, 'run.document_id'),
    trigger: oneOf(value.trigger, HARNESS_TRIGGERS, 'run.trigger'),
    task_id: optionalString(value.task_id, 'run.task_id'),
    attempt: expectInt(value.attempt, 'run.attempt'),
    status: oneOf(value.status, HARNESS_RUN_STATUSES, 'run.status'),
    started_at: expectString(value.started_at, 'run.started_at'),
    finished_at: optionalString(value.finished_at, 'run.finished_at'),
    provider: optionalString(value.provider, 'run.provider'),
    model: optionalString(value.model, 'run.model'),
  };
}

function parseEvent(value: unknown): HarnessEvent {
  if (!isRecord(value)) throw new HarnessContractError('Evento fora do contrato.');
  return {
    sequence: expectInt(value.sequence, 'event.sequence'),
    stage: oneOf(value.stage, HARNESS_STAGES, 'event.stage'),
    status: oneOf(value.status, HARNESS_EVENT_STATUSES, 'event.status'),
    rule_id: optionalString(value.rule_id, 'event.rule_id'),
    chunk_index: optionalInt(value.chunk_index, 'event.chunk_index'),
    chunk_total: optionalInt(value.chunk_total, 'event.chunk_total'),
    attempt: expectInt(value.attempt, 'event.attempt'),
    started_at: optionalString(value.started_at, 'event.started_at'),
    ended_at: optionalString(value.ended_at, 'event.ended_at'),
    duration_ms: optionalInt(value.duration_ms, 'event.duration_ms'),
    message_code: optionalString(value.message_code, 'event.message_code'),
    metrics: parseMetrics(value.metrics),
  };
}

/** Valida a resposta de `runs/latest` antes de uso (fronteira de confianca). */
export function parseLatestHarnessRun(data: unknown): LatestHarnessRunResponse {
  if (!isRecord(data)) throw new HarnessContractError('Resposta do harness fora do contrato.');
  if (!Array.isArray(data.events)) throw new HarnessContractError('Campo events fora do contrato.');
  return {
    run: data.run === null || data.run === undefined ? null : parseRun(data.run),
    events: data.events.map(parseEvent),
    next_after_seq: expectInt(data.next_after_seq, 'next_after_seq'),
  };
}

/** GET runs/latest com `after_seq`: devolve somente eventos com sequence maior. */
export async function fetchLatestHarnessRun(
  documentId: string,
  afterSeq: number,
  signal?: AbortSignal,
): Promise<LatestHarnessRunResponse> {
  const response = await apiClient.get<unknown>(
    `/api/v1/documents/${resourceId(documentId)}/harness/runs/latest`,
    { params: { after_seq: afterSeq }, signal },
  );
  return parseLatestHarnessRun(response.data);
}

// ---------------------------------------------------------------------------
// Estado incremental (pura)
// ---------------------------------------------------------------------------

export interface HarnessRunSnapshot {
  run: HarnessRun | null;
  events: HarnessEvent[];
  nextAfterSeq: number;
}

export const EMPTY_HARNESS_SNAPSHOT: HarnessRunSnapshot = { run: null, events: [], nextAfterSeq: 0 };

/** Ordena por sequence e remove duplicatas (a ultima ocorrencia de cada sequence prevalece). */
export function sortAndDedupeEvents(events: readonly HarnessEvent[]): HarnessEvent[] {
  const bySequence = new Map<number, HarnessEvent>();
  for (const event of events) bySequence.set(event.sequence, event);
  return [...bySequence.values()].sort((a, b) => a.sequence - b.sequence);
}

export function isRunActive(run: HarnessRun | null): boolean {
  return run?.status === 'RUNNING';
}

/**
 * Aplica uma resposta de `runs/latest` ao estado anterior.
 * Se a execucao mudou enquanto se pedia apenas novidades (`after_seq` > 0), o estado nao e
 * misturado: `restart` indica que a consulta deve ser refeita com `after_seq` 0.
 */
export function applyLatestResponse(
  previous: HarnessRunSnapshot,
  requestedAfterSeq: number,
  response: LatestHarnessRunResponse,
): { snapshot: HarnessRunSnapshot; restart: boolean } {
  if (response.run === null) {
    return { snapshot: EMPTY_HARNESS_SNAPSHOT, restart: false };
  }
  const sameRun = previous.run?.id === response.run.id;
  if (!sameRun && requestedAfterSeq > 0) {
    return { snapshot: previous, restart: true };
  }
  if (sameRun) {
    return {
      snapshot: {
        run: response.run,
        events: sortAndDedupeEvents([...previous.events, ...response.events]),
        nextAfterSeq: Math.max(previous.nextAfterSeq, response.next_after_seq),
      },
      restart: false,
    };
  }
  return {
    snapshot: {
      run: response.run,
      events: sortAndDedupeEvents(response.events),
      nextAfterSeq: response.next_after_seq,
    },
    restart: false,
  };
}

// ---------------------------------------------------------------------------
// Tempo e formatacao
// ---------------------------------------------------------------------------

/** Converte data do servidor (UTC sem fuso) em milissegundos. Sem fuso explicito, assume UTC. */
export function parseServerTimestamp(value: string | null | undefined): number | null {
  if (!value) return null;
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/i.test(value);
  const parsed = Date.parse(hasZone ? value : `${value}Z`);
  return Number.isNaN(parsed) ? null : parsed;
}

/** Tempo total da execucao: ate `finished_at`, ou ate `nowMs` enquanto estiver em andamento. */
export function runElapsedMs(run: HarnessRun, nowMs: number): number | null {
  const start = parseServerTimestamp(run.started_at);
  const end = run.finished_at ? parseServerTimestamp(run.finished_at) : run.status === 'RUNNING' ? nowMs : null;
  if (start === null || end === null) return null;
  return Math.max(0, end - start);
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms) || ms < 0) return '—';
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1).replace('.', ',')} s`;
  const minutes = Math.floor(ms / 60_000);
  const seconds = Math.round((ms % 60_000) / 1000);
  return `${minutes} min ${String(seconds).padStart(2, '0')} s`;
}

// ---------------------------------------------------------------------------
// Rotulos (pt-BR)
// ---------------------------------------------------------------------------

export const HARNESS_STAGE_LABELS: Record<HarnessStage, string> = {
  INGEST: 'Recebimento do arquivo',
  STORE: 'Armazenamento',
  QUEUE: 'Enfileiramento',
  EXTRACT: 'Extração de texto',
  OCR: 'Reconhecimento óptico (OCR)',
  CLASSIFY: 'Classificação do documento',
  RULES_DETERMINISTIC: 'Regras determinísticas',
  MAKER: 'Maker (avaliação por IA)',
  CHECKER: 'Checker (auditoria por IA)',
  VALIDATE: 'Validação de fundamentação',
  PERSIST: 'Gravação do laudo',
};

export const HARNESS_EVENT_STATUS_LABELS: Record<HarnessEventStatus, string> = {
  STARTED: 'Em andamento',
  SUCCEEDED: 'Concluída',
  FAILED: 'Falhou',
  SKIPPED: 'Não executada',
  RETRYING: 'Nova tentativa',
};

export const HARNESS_RUN_STATUS_PRESENTATION: Record<HarnessRunStatus, StatusPresentation> = {
  RUNNING: { label: 'Em execução', tone: 'warning' },
  COMPLETED: { label: 'Concluída', tone: 'success' },
  FAILED: { label: 'Falhou', tone: 'danger' },
  EXTRACTION_FAILED: { label: 'Falha na extração', tone: 'danger' },
};

export const HARNESS_TRIGGER_LABELS: Record<HarnessTrigger, string> = {
  UPLOAD: 'Envio do documento',
  VERIFY: 'Verificação de conformidade',
};

/** Codigos de `message_code` traduzidos (docs/development/harness.md, secao 3, e codigos do motor). */
export const HARNESS_MESSAGE_LABELS: Record<string, string> = {
  LLM_HTTP_429: 'Provedor de IA com limite de requisições (HTTP 429); nova tentativa',
  LLM_HTTP_5XX: 'Provedor de IA indisponível (HTTP 5xx); nova tentativa',
  LLM_UNAVAILABLE: 'Provedor de IA não respondeu',
  LLM_TIMEOUT: 'Tempo limite da chamada à IA',
  LLM_NOT_EXECUTED: 'Avaliação por IA não executada',
  BUDGET_EXHAUSTED: 'Orçamento de avaliação do documento esgotado',
  LLM_BUDGET_EXHAUSTED: 'Orçamento de avaliação por IA esgotado',
  GROUNDING_FAILED: 'Citação não encontrada no texto do documento',
  CHECKER_REJECTED: 'Checker reprovou a avaliação do Maker',
  DETERMINISTIC_NO_LLM: 'Avaliada por regra determinística, sem IA',
  LLM_REQUIRED: 'Regra depende de avaliação por IA (Maker-Checker)',
  OCR_NOT_NEEDED: 'Texto nativo: OCR não necessário',
  QUEUE_UNAVAILABLE: 'Fila de processamento indisponível',
  PERSIST_CONFLICT: 'Conflito de concorrência ao gravar o resultado',
  PERSIST_ERROR: 'Falha ao gravar o resultado',
  EVENT_LIMIT: 'Limite de eventos da execução atingido',
  DOCUMENT_TOO_LONG_FOR_LLM: 'Documento longo demais para avaliação por IA',
};

export function describeMessageCode(code: string | null | undefined): string | null {
  if (!code) return null;
  return HARNESS_MESSAGE_LABELS[code] ?? `Código ${code}`;
}

const METRIC_LABELS: Record<string, string> = {
  pages: 'Páginas',
  ocr_pages: 'Páginas com OCR',
  ocr_attempted_pages: 'Páginas com OCR tentado',
  ocr_failed_pages: 'Páginas com OCR falho',
  bytes: 'Tamanho',
  chunks_evaluated: 'Blocos avaliados',
  document_type: 'Tipologia',
  identified: 'Tipologia identificada',
  grounded: 'Fundamentada',
  related: 'Pertinente',
  parsed: 'Resposta interpretada',
  approved: 'Aprovada pelo Checker',
  result: 'Resultado',
  http_status: 'HTTP',
  http_attempt: 'Tentativa HTTP',
  http_attempts: 'Tentativas HTTP',
};

const RESULT_CODE_LABELS: Record<string, string> = {
  COMPLIANT: 'Conforme',
  NON_COMPLIANT: 'Não conforme',
  MANUAL_REVIEW_REQUIRED: 'Revisão manual',
  NOT_APPLICABLE: 'Não aplicável',
};

export interface HarnessMetricEntry {
  key: string;
  label: string;
  value: string;
}

function formatMetricValue(value: HarnessMetricValue): string {
  if (typeof value === 'boolean') return value ? 'Sim' : 'Não';
  if (typeof value === 'number') return value.toLocaleString('pt-BR', { maximumFractionDigits: 3 });
  return RESULT_CODE_LABELS[value] ?? value;
}

export function describeMetrics(metrics: Record<string, HarnessMetricValue> | null): HarnessMetricEntry[] {
  if (!metrics) return [];
  return Object.entries(metrics)
    .filter(([, value]) => typeof value !== 'string' || CODE_PATTERN.test(value))
    .map(([key, value]) => ({
      key,
      label: METRIC_LABELS[key] ?? key,
      value: formatMetricValue(value),
    }));
}

// ---------------------------------------------------------------------------
// Tipos de avaliacao (diferenciacao visual obrigatoria)
// ---------------------------------------------------------------------------

export type EvaluationKind = 'DETERMINISTIC' | 'HYBRID' | 'ALGORITHMIC_VALIDATION' | 'HUMAN_REVIEW' | 'PIPELINE';

export const EVALUATION_KIND_LABELS: Record<EvaluationKind, string> = {
  DETERMINISTIC: 'Avaliação determinística, sem IA',
  HYBRID: 'Avaliação híbrida com IA',
  ALGORITHMIC_VALIDATION: 'Validação algorítmica',
  HUMAN_REVIEW: 'Revisão humana, sem IA',
  PIPELINE: 'Etapa do pipeline',
};

export function evaluationKindOfStage(stage: HarnessStage): EvaluationKind {
  switch (stage) {
    case 'RULES_DETERMINISTIC':
      return 'DETERMINISTIC';
    case 'MAKER':
    case 'CHECKER':
      return 'HYBRID';
    case 'VALIDATE':
      return 'ALGORITHMIC_VALIDATION';
    default:
      return 'PIPELINE';
  }
}

/** Tipo de avaliacao de uma regra do laudo, a partir de `checker_type` do backend. */
export function evaluationKindOfCheck(checkerType: string): EvaluationKind {
  if (checkerType === 'DETERMINISTIC') return 'DETERMINISTIC';
  if (checkerType === 'MAKER_CHECKER') return 'HYBRID';
  return 'PIPELINE';
}

// ---------------------------------------------------------------------------
// Timeline
// ---------------------------------------------------------------------------

export interface HarnessTimelineItem {
  sequence: number;
  stage: HarnessStage;
  stageLabel: string;
  kind: EvaluationKind;
  status: HarnessEventStatus;
  statusLabel: string;
  ruleId: string | null;
  blockLabel: string | null;
  attempt: number;
  durationLabel: string;
  message: string | null;
  metrics: HarnessMetricEntry[];
  isFailure: boolean;
  isRetry: boolean;
}

export function toTimelineItems(events: readonly HarnessEvent[]): HarnessTimelineItem[] {
  return sortAndDedupeEvents(events).map((event) => ({
    sequence: event.sequence,
    stage: event.stage,
    stageLabel: HARNESS_STAGE_LABELS[event.stage],
    kind: evaluationKindOfStage(event.stage),
    status: event.status,
    statusLabel: HARNESS_EVENT_STATUS_LABELS[event.status],
    ruleId: event.rule_id,
    blockLabel:
      event.chunk_total !== null && event.chunk_total > 1 && event.chunk_index !== null
        ? `Bloco ${event.chunk_index} de ${event.chunk_total}`
        : null,
    attempt: event.attempt,
    durationLabel: formatDuration(event.duration_ms),
    message: describeMessageCode(event.message_code),
    metrics: describeMetrics(event.metrics),
    isFailure: event.status === 'FAILED',
    isRetry: event.status === 'RETRYING',
  }));
}

// ---------------------------------------------------------------------------
// Progresso (somente com denominadores reais)
// ---------------------------------------------------------------------------

export interface HarnessCounter {
  done: number;
  total: number;
}

export interface HarnessProgress {
  /** Blocos com CHECKER concluido sobre os blocos das regras que ja iniciaram avaliacao por IA. */
  blocks: HarnessCounter | null;
  /** Regras concluidas sobre o total do catalogo de regras (`GET /compliance/rules`). */
  rules: HarnessCounter | null;
  /** Etapas com ao menos um SUCCEEDED. Sem denominador: exibido como contagem. */
  stagesCompleted: number;
}

const TERMINAL_EVENT_STATUSES: ReadonlySet<HarnessEventStatus> = new Set(['SUCCEEDED', 'FAILED', 'SKIPPED']);

export function deriveHarnessProgress(
  events: readonly HarnessEvent[],
  totalRules: number | null,
): HarnessProgress {
  const blockTotals = new Map<string, number>();
  const blocksDone = new Set<string>();
  const rulesDone = new Set<string>();
  const stagesSucceeded = new Set<HarnessStage>();

  for (const event of sortAndDedupeEvents(events)) {
    const terminal = TERMINAL_EVENT_STATUSES.has(event.status);
    if (event.status === 'SUCCEEDED') stagesSucceeded.add(event.stage);
    if (!event.rule_id) continue;

    if (event.stage === 'MAKER' || event.stage === 'CHECKER') {
      const chunkTotal = event.chunk_total ?? 1;
      blockTotals.set(event.rule_id, Math.max(blockTotals.get(event.rule_id) ?? 0, chunkTotal));
      if (event.stage === 'CHECKER' && terminal) {
        blocksDone.add(`${event.rule_id}#${event.chunk_index ?? 1}`);
      }
    }

    const ruleFinished =
      (event.stage === 'RULES_DETERMINISTIC' && event.status === 'SUCCEEDED') ||
      (event.stage === 'VALIDATE' && terminal);
    if (ruleFinished) rulesDone.add(event.rule_id);
  }

  let blockTotal = 0;
  for (const total of blockTotals.values()) blockTotal += total;

  return {
    blocks:
      blockTotals.size > 0
        ? { done: Math.min(blocksDone.size, blockTotal), total: blockTotal }
        : null,
    rules:
      totalRules !== null && totalRules > 0
        ? { done: Math.min(rulesDone.size, totalRules), total: totalRules }
        : null,
    stagesCompleted: stagesSucceeded.size,
  };
}

// ---------------------------------------------------------------------------
// Maker-Checker por regra (laudo)
// ---------------------------------------------------------------------------

export interface MakerCheckerRuleView {
  ruleId: string;
  ruleTitle: string;
  /** Motivo de a IA nao ter rodado; nulo quando o Maker produziu avaliacao. */
  unavailableReason: string | null;
  maker: {
    assessmentLabel: string | null;
    citation: string | null;
    confidence: number | null;
  };
  /** Fundamentacao: a citacao existe literalmente no documento. */
  grounded: boolean | null;
  /** Pertinencia: a citacao se refere ao criterio da regra. */
  related: boolean | null;
  checker: {
    verdictLabel: string;
    independentLabel: string | null;
    hallucinationDetected: boolean | null;
    confidence: number | null;
  };
  decision: {
    label: string;
    manual: boolean;
    reasons: string[];
  };
}

export type MakerCheckerInput = Pick<ComplianceCheckResult, 'rule_id' | 'rule_title' | 'status' | 'checker_type' | 'evidence'>;

function asRecord(value: unknown): Record<string, unknown> | null {
  return isRecord(value) ? value : null;
}

function asProbability(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1 ? value : null;
}

function assessmentLabel(value: unknown): string | null {
  return typeof value === 'string' && CODE_PATTERN.test(value) ? presentStatus(value).label : null;
}

const CHECKER_VERDICT_LABELS: Record<string, string> = {
  APPROVED: 'Aprovada',
  REJECTED: 'Reprovada',
};

/** Monta a visao do Maker-Checker de uma regra; a decisao final vem do status do laudo. */
export function buildMakerCheckerView(check: MakerCheckerInput): MakerCheckerRuleView {
  const evidence = asRecord(check.evidence) ?? {};
  const maker = asRecord(evidence.maker_output);
  const checker = asRecord(evidence.checker_output);
  const errorCode = typeof evidence.error === 'string' && CODE_PATTERN.test(evidence.error) ? evidence.error : null;
  const grounded = typeof evidence.evidence_grounded === 'boolean' ? evidence.evidence_grounded : null;
  const related = typeof evidence.evidence_related === 'boolean' ? evidence.evidence_related : null;
  const verdict = typeof checker?.validation === 'string' ? checker.validation : null;
  const independentAssessment = typeof checker?.independent_assessment === 'string' ? checker.independent_assessment : null;
  const makerAssessment = typeof maker?.assessment === 'string' ? maker.assessment : null;
  const hallucination = typeof checker?.hallucination_detected === 'boolean' ? checker.hallucination_detected : null;
  const manual = check.status === 'MANUAL_REVIEW_REQUIRED';

  const unavailableReason = maker === null
    ? `Avaliação semântica indisponível — encaminhada para revisão manual${
        errorCode ? `: ${describeMessageCode(errorCode)}` : ''
      }`
    : null;

  const reasons: string[] = [];
  if (manual) {
    if (unavailableReason) reasons.push('Avaliação semântica não executada');
    if (grounded === false) reasons.push('Citação não encontrada literalmente no documento (fundamentação falhou)');
    if (related === false) reasons.push('Citação não pertinente ao critério da regra (pertinência falhou)');
    if (maker !== null && verdict !== 'APPROVED') reasons.push('Checker não aprovou a avaliação do Maker');
    if (hallucination === true) reasons.push('Checker sinalizou possível alucinação');
    if (maker !== null && independentAssessment !== null && independentAssessment !== makerAssessment) {
      reasons.push('Avaliação independente do Checker divergiu da do Maker');
    }
    if (reasons.length === 0) reasons.push('Proposta não atendeu aos critérios de aprovação automática');
  } else if (check.status === 'COMPLIANT' || check.status === 'NON_COMPLIANT') {
    reasons.push(check.status === 'COMPLIANT' ? 'Critério atendido' : 'Critério não atendido');
    if (evidence.is_verified === true) {
      reasons.push('Citação literal localizada no documento');
      reasons.push('Citação pertinente ao critério da regra');
      reasons.push('Avaliação aprovada pelo Checker');
    }
  }

  const citation = typeof maker?.extracted_value === 'string' && maker.extracted_value.trim()
    ? maker.extracted_value.trim()
    : null;

  return {
    ruleId: check.rule_id,
    ruleTitle: check.rule_title,
    unavailableReason,
    maker: {
      assessmentLabel: assessmentLabel(makerAssessment),
      citation,
      confidence: asProbability(maker?.confidence),
    },
    grounded,
    related,
    checker: {
      verdictLabel: verdict !== null ? (CHECKER_VERDICT_LABELS[verdict] ?? 'Sem veredito') : 'Não executado',
      independentLabel: assessmentLabel(independentAssessment),
      hallucinationDetected: hallucination,
      confidence: asProbability(checker?.confidence),
    },
    decision: {
      label: presentStatus(check.status).label,
      manual,
      reasons,
    },
  };
}
