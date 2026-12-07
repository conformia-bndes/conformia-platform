import { isAxiosError, type AxiosError } from 'axios';
import type { DocumentItem, ReviewDecision, ReviewState } from './api';

export type CheckStatus = 'COMPLIANT' | 'NON_COMPLIANT' | 'MANUAL_REVIEW_REQUIRED' | 'NOT_APPLICABLE';

export type StatusTone = 'success' | 'danger' | 'warning' | 'neutral';

export interface StatusPresentation {
  label: string;
  tone: StatusTone;
}

const STATUS_PRESENTATION: Record<CheckStatus, StatusPresentation> = {
  COMPLIANT: { label: 'Conforme', tone: 'success' },
  NON_COMPLIANT: { label: 'Não Conforme', tone: 'danger' },
  MANUAL_REVIEW_REQUIRED: { label: 'Revisão Manual', tone: 'warning' },
  NOT_APPLICABLE: { label: 'Não Aplicável', tone: 'neutral' },
};

/**
 * Rótulo e tom visual de um status de regra ou laudo. Status desconhecido nunca é
 * apresentado como conforme: cai em revisão manual.
 */
export function presentStatus(status: string): StatusPresentation {
  return STATUS_PRESENTATION[status as CheckStatus] ?? STATUS_PRESENTATION.MANUAL_REVIEW_REQUIRED;
}

export const TONE_CLASSES: Record<StatusTone, string> = {
  success: 'bg-bndes-green-tint text-bndes-green-ink border border-bndes-green-border',
  danger: 'bg-bndes-orange-tint text-bndes-orange-ink border border-bndes-orange-border',
  warning: 'bg-bndes-ochre-tint text-bndes-ochre-ink border border-bndes-ochre-border',
  neutral: 'bg-bndes-surface-muted text-bndes-ink-secondary border border-bndes-border',
};

/** Detalhe voltado ao analista enviado pelo backend em erros 4xx (nunca em 5xx). */
function backendDetail(error: AxiosError): string | null {
  const data: unknown = error.response?.data;
  if (typeof data !== 'object' || data === null || !('detail' in data)) {
    return null;
  }
  const detail = data.detail;
  return typeof detail === 'string' && detail.trim() ? detail : null;
}

/**
 * Mensagem legível para o analista a partir de uma falha de chamada à API.
 * Distingue tempo esgotado, falha de conexão (inclui bloqueio CORS, que o navegador não
 * diferencia), não autorizado, limite de requisições, erro do servidor e erro do cliente.
 * Corpo de erro 5xx e stack trace nunca são exibidos.
 */
export function describeApiError(error: unknown, fallback: string): string {
  if (!isAxiosError(error)) {
    return fallback;
  }

  if (error.code === 'ETIMEDOUT' || (error.code === 'ECONNABORTED' && /timeout/i.test(error.message))) {
    return `${fallback} A requisição excedeu o tempo limite. Aguarde e tente novamente.`;
  }

  const status = error.response?.status;
  if (status === undefined) {
    return `${fallback} Não foi possível conectar à API: verifique se o backend está em execução e se o navegador tem acesso a ele (rede ou origem bloqueada por CORS).`;
  }

  if (status >= 500) {
    return `${fallback} O servidor não concluiu a operação (HTTP ${status}). Tente novamente em instantes; se persistir, informe este código ao suporte.`;
  }

  const detail = backendDetail(error);
  if (detail) {
    return detail;
  }
  if (status === 401) {
    return `${fallback} Chave pessoal ausente ou inválida. Informe sua chave de analista novamente.`;
  }
  if (status === 403) {
    return `${fallback} Seu perfil de analista não permite esta operação.`;
  }
  if (status === 429) {
    return `${fallback} Muitas requisições em sequência. Aguarde alguns instantes e tente novamente.`;
  }
  return `${fallback} (HTTP ${status})`;
}

const REVIEW_STATE_PRESENTATION: Record<ReviewState, StatusPresentation> = {
  NO_REVIEW: { label: 'Sem Revisão', tone: 'neutral' },
  PENDING_CHECK: { label: 'Aguardando 2º Analista', tone: 'warning' },
  FINAL: { label: 'Revisão Concluída', tone: 'success' },
  RETURNED: { label: 'Devolvida para Nova Proposta', tone: 'danger' },
};

export function presentReviewState(state: string): StatusPresentation {
  return REVIEW_STATE_PRESENTATION[state as ReviewState] ?? REVIEW_STATE_PRESENTATION.NO_REVIEW;
}

/**
 * Rótulo e tom semântico do resumo da revisão humana.
 * Quando FINAL, o tom reflete a decisão final (REJEITAR = danger, EXCEÇÃO = warning, APROVAR = success).
 */
export function presentReviewSummary(
  state: string,
  finalDecision: string | null | undefined,
): StatusPresentation {
  const base = presentReviewState(state);
  if (state !== 'FINAL' || !finalDecision) {
    return base;
  }

  // Somente APPROVE e exibido como sucesso; decisao desconhecida nunca parece conforme.
  let tone: StatusTone = 'warning';
  if (finalDecision === 'APPROVE') {
    tone = 'success';
  } else if (finalDecision === 'REJECT') {
    tone = 'danger';
  }

  return {
    label: `${base.label} • ${presentReviewDecision(finalDecision)}`,
    tone,
  };
}

const REVIEW_EVENT_PRESENTATION: Record<string, StatusPresentation> = {
  PROPOSED: { label: 'Proposta', tone: 'neutral' },
  CONFIRMED: { label: 'Confirmada', tone: 'success' },
  RETURNED: { label: 'Devolvida', tone: 'danger' },
};

export function presentReviewEventType(eventType: string): StatusPresentation {
  return REVIEW_EVENT_PRESENTATION[eventType] ?? { label: eventType, tone: 'neutral' };
}

const RULE_TYPE_LABELS: Record<string, string> = {
  DETERMINISTIC: 'Determinística',
  HYBRID: 'Híbrida (IA + Regras)',
};

export function presentRuleType(ruleType: string): string {
  return RULE_TYPE_LABELS[ruleType] ?? ruleType;
}

const DOCUMENT_TYPE_LABELS: Record<string, string> = {
  CND_FEDERAL: 'CND Federal (RFB / PGFN)',
  CRF_FGTS: 'CRF FGTS (Caixa)',
  CNDT_TRABALHISTA: 'CNDT Trabalhista (TST)',
  FALENCIA_RECUPERACAO: 'Certidão de Falência e Recuperação',
  LICENCA_AMBIENTAL: 'Licença Ambiental',
  INTEGRIDADE_CEIS_CNEP: 'Consulta CEIS / CNEP',
};

export function presentDocumentType(docType: string | null | undefined): string {
  if (!docType) return 'Não identificada (revisão manual)';
  return DOCUMENT_TYPE_LABELS[docType] ?? docType;
}

const EXTRACTED_FIELD_LABELS: Record<string, string> = {
  document_type: 'Tipo de Documento',
  cnpj: 'CNPJ',
  razao_social: 'Razão Social',
  data_validade: 'Data de Validade',
  data_emissao: 'Data de Emissão',
  numero_certidao: 'Número da Certidão',
  codigo_controle: 'Código de Controle',
  situacao: 'Situação',
};

export function presentExtractedFieldName(name: string): string {
  return EXTRACTED_FIELD_LABELS[name] ?? name;
}

const AUDIT_ACTION_LABELS: Record<string, string> = {
  DOCUMENT_UPLOADED: 'Documento Enviado',
  COMPLIANCE_VERIFIED: 'Conformidade Avaliada',
  REVIEW_PROPOSED: 'Revisão Proposta',
  REVIEW_CONFIRMED: 'Revisão Confirmada',
  REVIEW_RETURNED: 'Revisão Devolvida',
};

export function presentAuditAction(action: string): string {
  return AUDIT_ACTION_LABELS[action] ?? action;
}

const AUDIT_ENTITY_LABELS: Record<string, string> = {
  DOCUMENT: 'Documento',
  COMPLIANCE: 'Laudo',
  REVIEW: 'Revisão',
};

export function presentAuditEntity(entityType: string): string {
  return AUDIT_ENTITY_LABELS[entityType] ?? entityType;
}

const REVIEW_DECISION_LABELS: Record<ReviewDecision, string> = {
  APPROVE: 'Aprovar Laudo',
  REJECT: 'Reprovar Laudo',
  EXCEPTION: 'Aprovar com Exceção Motivada',
};

export function presentReviewDecision(decision: string | null | undefined): string {
  if (!decision) return '-';
  return REVIEW_DECISION_LABELS[decision as ReviewDecision] ?? decision;
}

export type DocumentProcessingStatus =
  | 'PENDING'
  | 'PROCESSING'
  | 'COMPLETED'
  | 'FAILED'
  | 'EXTRACTION_FAILED';

const DOCUMENT_STATUS_PRESENTATION: Record<DocumentProcessingStatus, StatusPresentation> = {
  PENDING: { label: 'Na Fila', tone: 'neutral' },
  PROCESSING: { label: 'Processando OCR/IDP...', tone: 'warning' },
  COMPLETED: { label: 'Concluído', tone: 'success' },
  FAILED: { label: 'Falhou', tone: 'danger' },
  EXTRACTION_FAILED: { label: 'Falha na Extração', tone: 'danger' },
};

export function presentDocumentStatus(status: string): StatusPresentation {
  return (
    DOCUMENT_STATUS_PRESENTATION[status as DocumentProcessingStatus] ?? {
      label: status || 'Desconhecido',
      tone: 'neutral',
    }
  );
}

const RULE_EVIDENCE_LABELS: Record<string, string> = {
  matched_keywords: 'Palavras-chave encontradas',
  matched_anti_keywords: 'Termos impeditivos',
  matched_manual_review_keywords: 'Termos para revisão manual',
  missing_keywords: 'Termos ausentes',
  matched_regex_patterns: 'Padrões validados',
  validity_date: 'Validade extraída',
  document_type: 'Tipologia',
  evidence: 'Citação literal',
  reasoning: 'Fundamentação',
  hallucination_detected: 'Inconsistência detectada',
};

function formatEvidenceValue(value: unknown): string {
  if (Array.isArray(value)) {
    return value.map((item) => formatEvidenceValue(item)).join(', ');
  }
  if (typeof value === 'boolean') {
    return value ? 'Sim' : 'Não';
  }
  if (typeof value === 'object' && value !== null) {
    try {
      return JSON.stringify(value);
    } catch {
      return String(value);
    }
  }
  return String(value);
}

export interface FormattedRuleEvidence {
  key: string;
  label: string;
  displayValue: string;
}

export interface RuleCitation {
  text: string;
  page: number | null;
  matchedTerm?: string;
}

/** Extrai citações literais e respectivas páginas da evidência de uma regra (RF08 / #55). */
export function extractRuleCitations(
  evidence: Record<string, unknown> | null | undefined,
): RuleCitation[] {
  if (!evidence) return [];

  const rawCitations = evidence.citations;
  const citations: RuleCitation[] = [];
  if (Array.isArray(rawCitations)) {
    for (const item of rawCitations) {
      if (typeof item === 'object' && item !== null) {
        const record = item as Record<string, unknown>;
        const text = typeof record.text === 'string' ? record.text.trim() : '';
        if (!text) continue;
        const page =
          typeof record.page === 'number' && Number.isFinite(record.page) && record.page >= 1
            ? Math.trunc(record.page)
            : null;
        const matchedTerm =
          typeof record.matched_term === 'string' && record.matched_term.trim()
            ? record.matched_term.trim()
            : undefined;
        citations.push({ text, page, matchedTerm });
      }
    }
  }

  if (citations.length === 0) {
    const makerOutput = evidence.maker_output;
    if (typeof makerOutput === 'object' && makerOutput !== null) {
      const quote = (makerOutput as Record<string, unknown>).extracted_value;
      if (typeof quote === 'string' && quote.trim()) {
        citations.push({ text: quote.trim(), page: null });
      }
    }
  }

  return citations;
}

/**
 * Chaves do Maker-Checker exibidas no painel proprio (MakerCheckerPanel) e nunca como chips:
 * as saidas do Maker e do Checker sao JSON bruto e nao entram na interface como texto.
 */
const MAKER_CHECKER_PANEL_KEYS: ReadonlySet<string> = new Set([
  'citations',
  'maker_output',
  'checker_output',
  'evidence_grounded',
  'evidence_related',
  'is_verified',
  'final_confidence',
  'chunks_evaluated',
  'reasoning',
  'error',
  'status',
]);

/** Formata o dicionário de evidência por regra para exibição legível sem [object Object]. */
export function formatRuleEvidenceEntries(
  evidence: Record<string, unknown> | null | undefined,
): FormattedRuleEvidence[] {
  if (!evidence) return [];

  return Object.entries(evidence)
    .filter(([key, value]) => {
      if (MAKER_CHECKER_PANEL_KEYS.has(key)) return false;
      if (value === null || value === undefined) return false;
      if (Array.isArray(value) && value.length === 0) return false;
      return true;
    })
    .map(([key, value]) => ({
      key,
      label: RULE_EVIDENCE_LABELS[key] ?? key,
      displayValue: formatEvidenceValue(value),
    }));
}

/**
 * Texto de exibição do valor de um campo extraído. Valores ausentes caem no texto bruto
 * (`raw_value`) e, sem ele, em "-"; objetos e listas viram JSON em vez de "[object Object]".
 */
export function formatExtractedValue(value: unknown, rawValue?: string | null): string {
  if (value === null || value === undefined || (typeof value === 'string' && !value.trim())) {
    return rawValue && rawValue.trim() ? rawValue : '-';
  }
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  try {
    return JSON.stringify(value) ?? String(value);
  } catch {
    return String(value);
  }
}

/**
 * Rótulo de confiança da extração, mostrado só quando ela é menor que 100% (OCR ou
 * heurística): sinaliza ao analista o trecho que merece conferência. Valor ausente ou
 * fora de [0, 1] não é exibido.
 */
export function formatConfidence(confidence: number | null | undefined): string | null {
  if (typeof confidence !== 'number' || !Number.isFinite(confidence)) return null;
  if (confidence < 0 || confidence >= 1) return null;
  return `Confiança ${Math.round(confidence * 100)}%`;
}

export type DocumentFilter =
  | 'ALL'
  | 'PENDING_CHECK'
  | 'RETURNED'
  | 'NO_REVIEW'
  | 'FINAL'
  | 'PROCESSING'
  | 'FAILED';

export function matchesDocumentFilter(doc: DocumentItem, filter: DocumentFilter): boolean {
  switch (filter) {
    case 'ALL':
      return true;
    case 'PENDING_CHECK':
      return doc.review_state === 'PENDING_CHECK';
    case 'RETURNED':
      return doc.review_state === 'RETURNED';
    case 'NO_REVIEW':
      return doc.review_state === 'NO_REVIEW';
    case 'FINAL':
      return doc.review_state === 'FINAL';
    case 'PROCESSING':
      return doc.status === 'PENDING' || doc.status === 'PROCESSING';
    case 'FAILED':
      return doc.status === 'FAILED' || doc.status === 'EXTRACTION_FAILED';
  }
}

export function filterDocuments(
  documents: DocumentItem[],
  filter: DocumentFilter,
  searchQuery: string,
): DocumentItem[] {
  const normalizedQuery = searchQuery.trim().toLowerCase();
  return documents.filter((doc) => {
    if (!matchesDocumentFilter(doc, filter)) return false;
    if (normalizedQuery && !doc.original_filename.toLowerCase().includes(normalizedQuery)) {
      return false;
    }
    return true;
  });
}

export function countDocumentsByFilter(
  documents: DocumentItem[],
): Record<DocumentFilter, number> {
  const counts: Record<DocumentFilter, number> = {
    ALL: documents.length,
    PENDING_CHECK: 0,
    RETURNED: 0,
    NO_REVIEW: 0,
    FINAL: 0,
    PROCESSING: 0,
    FAILED: 0,
  };

  for (const doc of documents) {
    if (doc.review_state === 'PENDING_CHECK') counts.PENDING_CHECK += 1;
    else if (doc.review_state === 'RETURNED') counts.RETURNED += 1;
    else if (doc.review_state === 'NO_REVIEW') counts.NO_REVIEW += 1;
    else if (doc.review_state === 'FINAL') counts.FINAL += 1;

    if (doc.status === 'PENDING' || doc.status === 'PROCESSING') counts.PROCESSING += 1;
    if (doc.status === 'FAILED' || doc.status === 'EXTRACTION_FAILED') counts.FAILED += 1;
  }

  return counts;
}

export type DocumentSortOrder = 'newest' | 'oldest';

export function sortDocuments(
  documents: DocumentItem[],
  sortOrder: DocumentSortOrder,
): DocumentItem[] {
  return [...documents].sort((a, b) => {
    const timeA = Date.parse(a.created_at) || 0;
    const timeB = Date.parse(b.created_at) || 0;
    return sortOrder === 'newest' ? timeB - timeA : timeA - timeB;
  });
}

export interface PaginatedResult<T> {
  items: T[];
  currentPage: number;
  totalPages: number;
  totalItems: number;
  startIndex: number;
  endIndex: number;
}

export function paginateDocuments<T>(
  items: T[],
  requestedPage: number,
  pageSize: number,
): PaginatedResult<T> {
  const totalItems = items.length;
  const safeSize = Math.max(1, pageSize);
  const totalPages = Math.max(1, Math.ceil(totalItems / safeSize));
  const currentPage = Math.min(Math.max(1, requestedPage), totalPages);
  const start = (currentPage - 1) * safeSize;
  const sliced = items.slice(start, start + safeSize);

  return {
    items: sliced,
    currentPage,
    totalPages,
    totalItems,
    startIndex: totalItems === 0 ? 0 : start + 1,
    endIndex: start + sliced.length,
  };
}

export interface ReviewQueueNavigation {
  items: DocumentItem[];
  currentIndex: number;
  total: number;
  previousDoc: DocumentItem | null;
  nextDoc: DocumentItem | null;
}

export function getReviewQueueNavigation(
  documents: DocumentItem[],
  activeDocumentId: string,
): ReviewQueueNavigation {
  const items = documents.filter((doc) => doc.status === 'COMPLETED');
  const currentIndex = items.findIndex((doc) => doc.id === activeDocumentId);
  const total = items.length;

  const previousDoc = currentIndex > 0 ? items[currentIndex - 1] : null;
  const nextDoc =
    currentIndex === -1
      ? items[0] ?? null
      : currentIndex < total - 1
        ? items[currentIndex + 1]
        : null;

  return {
    items,
    currentIndex,
    total,
    previousDoc,
    nextDoc,
  };
}
