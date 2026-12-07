import type { DocumentFilter, DocumentSortOrder } from './presentation';
import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '');

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Chave pessoal mantida estritamente em memória (nunca em localStorage/sessionStorage).
let sessionApiKey: string | null = null;

export function setApiKey(key: string | null): void {
  const trimmed = key?.trim() ?? '';
  sessionApiKey = trimmed.length > 0 ? trimmed : null;
}

export function getApiKey(): string | null {
  return sessionApiKey;
}

/** Extrai o identificador do analista (prefixo antes de ':') sem expor o segredo. */
export function getApiKeyLabel(key: string | null = sessionApiKey): string | null {
  if (!key) return null;
  const separatorIndex = key.indexOf(':');
  if (separatorIndex > 0) {
    return key.slice(0, separatorIndex);
  }
  return 'Chave ativa';
}

apiClient.interceptors.request.use((config) => {
  if (sessionApiKey) {
    config.headers.set('X-API-Key', sessionApiKey);
  } else {
    config.headers.delete('X-API-Key');
  }
  return config;
});

export interface HealthResponse {
  status: string;
  app_name?: string;
  version?: string;
  environment?: string;
  allow_anonymous_access?: boolean;
  timestamp: string;
  services: {
    database: string;
    redis: string;
    minio: string;
  };
}

export interface DocumentItem {
  id: string;
  original_filename: string;
  status: string;
  file_size: number;
  created_at: string;
  total_pages: number;
  overall_status?: string | null;
  review_state?: ReviewState | null;
}

export interface DocumentPage {
  total: number;
  items: DocumentItem[];
  counts: Record<DocumentFilter, number>;
  queue: {
    current_index: number;
    total: number;
    previous_doc: Pick<DocumentItem, 'id' | 'original_filename'> | null;
    next_doc: Pick<DocumentItem, 'id' | 'original_filename'> | null;
  } | null;
}

export interface DocumentQuery {
  filter_by: DocumentFilter;
  search: string;
  order: DocumentSortOrder;
  skip: number;
  limit: number;
  active_document_id?: string;
}

export interface PageEvidence {
  text: string;
  page: number;
  confidence?: number;
  bounding_box?: number[] | null;
}

export interface ExtractedField {
  name: string;
  value: unknown;
  raw_value?: string | null;
  confidence: number;
  evidence?: PageEvidence | null;
}

export interface ExtractionResult {
  document_type?: string | null;
  fields: Record<string, ExtractedField>;
  evidences: PageEvidence[];
  total_pages: number;
  tables: unknown[];
  full_text_preview?: string | null;
}

export interface ErrorDetail {
  code: string;
  message: string;
  details?: Record<string, unknown> | null;
  timestamp: string;
}

export interface ProcessingStatusResponse {
  document_id: string;
  filename: string;
  status: 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED' | 'EXTRACTION_FAILED';
  progress: number;
  message: string;
  extraction?: ExtractionResult | null;
  error?: ErrorDetail | null;
  created_at: string;
  updated_at: string;
}

export interface ComplianceRule {
  id: string;
  code: string;
  title: string;
  category: string;
  type: string;
  failure_message: string;
}

export interface ComplianceCheckResult {
  rule_id: string;
  rule_title: string;
  category: string;
  status: 'COMPLIANT' | 'NON_COMPLIANT' | 'MANUAL_REVIEW_REQUIRED' | 'NOT_APPLICABLE';
  confidence_score: number;
  checker_type: string;
  findings: string;
  evidence?: Record<string, unknown> | null;
}

export interface ComplianceReport {
  document_id: string;
  document_filename: string;
  document_type: string | null;
  overall_status: string;
  compliance_score: number;
  total_rules: number;
  evaluated_rules: number;
  compliant_rules: number;
  checks: ComplianceCheckResult[];
}

export interface AuditLogItem {
  id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  performed_by: string;
  details: Record<string, unknown>;
  timestamp: string;
}

export type ReviewDecision = 'APPROVE' | 'REJECT' | 'EXCEPTION';
export type ReviewState = 'NO_REVIEW' | 'PENDING_CHECK' | 'FINAL' | 'RETURNED';
export type ReviewEventType = 'PROPOSED' | 'CONFIRMED' | 'RETURNED';

export interface ReviewEvent {
  id: string;
  document_id: string;
  event_type: ReviewEventType;
  decision: ReviewDecision | null;
  justification: string;
  resolves_id: string | null;
  report_status: string | null;
  actor_id: string;
  actor_role: string;
  created_at: string;
}

export interface ReviewStateResponse {
  document_id: string;
  state: ReviewState;
  final_decision: ReviewDecision | null;
  pending_proposal_id: string | null;
  events: ReviewEvent[];
}

export function resourceId(value: string): string {
  // IDs atuais são UUIDs. Os identificadores legados também usam letras, números, hífen ou "_".
  if (value.length === 0 || value.length > 36 || /[^A-Za-z0-9_-]/.test(value)) {
    throw new Error('Identificador de recurso inválido.');
  }
  return encodeURIComponent(value);
}

export const apiService = {
  // Diagnóstico e Saúde
  async getHealth(): Promise<HealthResponse> {
    const res = await apiClient.get<HealthResponse>('/api/v1/health');
    return res.data;
  },

  // Documentos e Ingestão IDP
  async uploadDocument(file: File): Promise<DocumentItem> {
    const formData = new FormData();
    formData.append('file', file);
    const res = await apiClient.post<DocumentItem>('/api/v1/documents/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return res.data;
  },

  async listDocuments(params?: DocumentQuery): Promise<DocumentPage> {
    const res = await apiClient.get<DocumentPage>('/api/v1/documents', { params });
    return res.data;
  },

  async getDocument(id: string) {
    const res = await apiClient.get(`/api/v1/documents/${resourceId(id)}`);
    return res.data;
  },

  async getProcessingStatus(id: string): Promise<ProcessingStatusResponse> {
    const res = await apiClient.get<ProcessingStatusResponse>(`/api/v1/documents/${resourceId(id)}/processing`);
    return res.data;
  },

  async getReportPdf(id: string): Promise<Blob> {
    const res = await apiClient.get<Blob>(`/api/v1/compliance/results/${resourceId(id)}/pdf`, {
      responseType: 'blob',
    });
    return res.data;
  },

  async getDocumentFileBlob(id: string): Promise<Blob> {
    const res = await apiClient.get<Blob>(`/api/v1/documents/${resourceId(id)}/file`, {
      responseType: 'blob',
    });
    return res.data;
  },

  // Motor de Conformidade e Regras
  async verifyCompliance(documentId: string): Promise<ComplianceReport> {
    const res = await apiClient.post<ComplianceReport>(`/api/v1/compliance/verify/${resourceId(documentId)}`);
    return res.data;
  },

  async getComplianceResults(documentId: string): Promise<ComplianceReport> {
    const res = await apiClient.get<ComplianceReport>(`/api/v1/compliance/results/${resourceId(documentId)}`);
    return res.data;
  },

  async getRules(): Promise<{ total_rules: number; rules: ComplianceRule[] }> {
    const res = await apiClient.get('/api/v1/compliance/rules');
    return res.data;
  },

  // Trilha de Auditoria Imutável
  async getAuditTrail(): Promise<{ total: number; items: AuditLogItem[] }> {
    const res = await apiClient.get('/api/v1/compliance/audit-trail');
    return res.data;
  },

  // Revisão Humana (Maker-Checker)
  async getReviewState(documentId: string): Promise<ReviewStateResponse> {
    const res = await apiClient.get<ReviewStateResponse>(`/api/v1/compliance/reviews/${resourceId(documentId)}`);
    return res.data;
  },

  async proposeReview(
    documentId: string,
    decision: ReviewDecision,
    justification: string,
  ): Promise<ReviewEvent> {
    const res = await apiClient.post<ReviewEvent>(`/api/v1/compliance/reviews/${resourceId(documentId)}`, {
      decision,
      justification,
    });
    return res.data;
  },

  async confirmReview(
    documentId: string,
    proposalId: string,
    comment: string,
  ): Promise<ReviewEvent> {
    const res = await apiClient.post<ReviewEvent>(
      `/api/v1/compliance/reviews/${resourceId(documentId)}/${resourceId(proposalId)}/confirm`,
      { comment },
    );
    return res.data;
  },

  async returnReview(
    documentId: string,
    proposalId: string,
    comment: string,
  ): Promise<ReviewEvent> {
    const res = await apiClient.post<ReviewEvent>(
      `/api/v1/compliance/reviews/${resourceId(documentId)}/${resourceId(proposalId)}/return`,
      { comment },
    );
    return res.data;
  },
};
